"""Unit tests for shared/tap_random.py (specs/WAITS.md §5)."""
from __future__ import annotations

import os
import sys
import unittest

SHARED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared')
if SHARED not in sys.path:
    sys.path.insert(0, SHARED)

import tap_random


class TestTapRandom(unittest.TestCase):
    def test_off_mode_returns_exact_defaults(self):
        self.assertEqual(tap_random.delay_s(False, shop=True), 0.0)
        self.assertEqual(tap_random.delay_s(False, shop=False, base=0.3), 0.3)
        self.assertIsNone(tap_random.hold_s(False, shop=True))
        self.assertIsNone(tap_random.hold_s(False, shop=False))
        self.assertEqual(tap_random.jitter(100, 200, (40, 10), enabled=False), (100.0, 200.0))
        self.assertEqual(tap_random.scroll_shift(False), (0.0, 0.0))

    def test_triangular_endpoints(self):
        self.assertAlmostEqual(tap_random.tri(*tap_random.SHOP_DELAY, u_fn=lambda: 0.0), 0.080)
        self.assertAlmostEqual(tap_random.tri(*tap_random.SHOP_DELAY, u_fn=lambda: 1.0), 0.260)
        self.assertAlmostEqual(tap_random.tri(*tap_random.SHOP_HOLD, u_fn=lambda: 0.0), 0.050)
        self.assertAlmostEqual(tap_random.tri(*tap_random.SHOP_HOLD, u_fn=lambda: 1.0), 0.110)
        self.assertAlmostEqual(tap_random.tri(*tap_random.TOOL_DELAY, u_fn=lambda: 0.0), 0.150)
        self.assertAlmostEqual(tap_random.tri(*tap_random.TOOL_DELAY, u_fn=lambda: 1.0), 0.450)
        self.assertAlmostEqual(tap_random.tri(*tap_random.TOOL_HOLD, u_fn=lambda: 0.0), 0.060)
        self.assertAlmostEqual(tap_random.tri(*tap_random.TOOL_HOLD, u_fn=lambda: 1.0), 0.130)

    def test_distribution_bounds_and_concentration(self):
        import random
        rng = random.Random(20261227)
        n = 20_000
        sd = [tap_random.delay_s(True, shop=True, u_fn=rng.random) for _ in range(n)]
        td = [tap_random.delay_s(True, shop=False, base=0.2, u_fn=rng.random) for _ in range(n)]
        sh = [tap_random.hold_s(True, shop=True, u_fn=rng.random) for _ in range(n)]
        th = [tap_random.hold_s(True, shop=False, u_fn=rng.random) for _ in range(n)]

        self.assertTrue(all(0.080 <= x <= 0.260 for x in sd))
        self.assertTrue(all(0.350 <= x <= 0.650 for x in td))
        self.assertTrue(all(0.050 <= x <= 0.110 for x in sh))
        self.assertTrue(all(0.060 <= x <= 0.130 for x in th))
        # Triangular mean = (lo + mode + hi) / 3
        self.assertAlmostEqual(sum(sd) / n, (0.080 + 0.140 + 0.260) / 3, delta=0.005)
        self.assertAlmostEqual(sum(td) / n, 0.2 + (0.150 + 0.250 + 0.450) / 3, delta=0.005)

        # 2D symmetric triangular puts far fewer points in outer corners than 2D uniform (25% vs ~2%)
        corners = 0
        for _ in range(n):
            x, y = tap_random.jitter(0, 0, (40, 10), enabled=True, u_fn=rng.random)
            self.assertTrue(-40 <= x <= 40 and -10 <= y <= 10)
            if abs(x) > 20 and abs(y) > 5:
                corners += 1
        self.assertLess(corners / n, 0.08)

    def test_shift_drag_y_preserves_length(self):
        self.assertEqual(tap_random.shift_drag_y(160, 460, 20, 539), (180, 480))
        self.assertEqual(tap_random.shift_drag_y(10, 460, -25, 539), (0, 450))
        self.assertEqual(tap_random.shift_drag_y(160, 530, 25, 539), (169, 539))


if __name__ == '__main__':
    unittest.main()
