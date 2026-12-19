"""Pure checks of the Follow guide route model (routes.py). No game, no image, no ADB."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import routes  # noqa: E402
from routes import TALK_TRIES, TIREL_AREA1, RouteTracker, RouteUnexpected, Step, dirs_text  # noqa: E402


class StepTests(unittest.TestCase):
    def test_go_must_be_one_of_the_buttons(self):
        with self.assertRaises(ValueError):
            Step({'N', 'W'}, 'S')
        with self.assertRaises(ValueError):
            Step({'N', 'X'}, 'N')

    def test_tirel_area1_route(self):
        self.assertEqual([(dirs_text(s.ways), s.go) for s in TIREL_AREA1], [
            ('NW', 'N'), ('NEWS', 'N'), ('S', 'S'), ('NEWS', 'W'), ('NEW', 'W'), ('E', 'E'), ('NEW', 'N')])
        self.assertEqual([s.talk for s in TIREL_AREA1].count(True), 1)
        self.assertTrue(TIREL_AREA1[2].talk)
        self.assertIs(routes.ROUTES[('tirel', 1)], TIREL_AREA1)

    def test_consecutive_steps_never_share_a_set(self):
        # the bot confirms a move it did not see (story or battle cut in) by the next junction's set
        for route in routes.ROUTES.values():
            for a, b in zip(route, route[1:]):
                self.assertNotEqual(a.ways, b.ways)


class TrackerTests(unittest.TestCase):
    def test_moves_on_only_after_advance(self):
        r = RouteTracker()
        self.assertEqual(r.check({'N', 'W'}).go, 'N')
        # the compass has not gone yet (battle, camp, talk...): the same set is still the same step
        self.assertEqual(r.check({'W', 'N'}).go, 'N')
        self.assertEqual(r.index, 0)
        r.advance()
        self.assertEqual(r.index, 1)
        self.assertEqual(r.check({'N', 'E', 'W', 'S'}).go, 'N')

    def test_same_set_again_does_not_move_on(self):
        r = RouteTracker()
        for _ in range(3):
            r.check({'N', 'W'})
        self.assertEqual(r.index, 0)

    def test_unexpected_set_stops(self):
        r = RouteTracker()
        with self.assertRaises(RouteUnexpected) as e:
            r.check({'N', 'E'})
        self.assertEqual(str(e.exception), 'NE')
        self.assertEqual(e.exception.expected, frozenset({'N', 'W'}))
        # the old set after advancing is unexpected too (a desync is never followed silently)
        r.advance()
        with self.assertRaises(RouteUnexpected):
            r.check({'N', 'W'})

    def test_talk_without_bubble_goes_on(self):
        r = RouteTracker()
        r.advance()
        r.advance()
        step = r.check({'S'})
        self.assertTrue(step.talk)
        self.assertFalse(r.wants_talk(bubble_seen=False))
        self.assertTrue(r.wants_talk(bubble_seen=True))

    def test_talk_tries_are_limited(self):
        r = RouteTracker()
        r.advance()
        r.advance()
        for _ in range(TALK_TRIES):
            self.assertTrue(r.wants_talk(True))
            r.talked()
        self.assertFalse(r.wants_talk(True))
        r.advance()
        self.assertEqual(r.talk_tries, 0)
        self.assertFalse(r.wants_talk(True))        # step 4 is not a talk step

    def test_after_last_step_expects_boss_then_portal(self):
        r = RouteTracker()
        for step in TIREL_AREA1:
            r.check(step.ways)
            r.advance()
        self.assertTrue(r.done)
        self.assertIsNone(r.step)
        # the Clear Portal room shows N and S: the route has no step for it
        with self.assertRaises(RouteUnexpected):
            r.check({'N', 'S'})
        with self.assertRaises(RouteUnexpected):
            r.advance()

    def test_dirs_text(self):
        self.assertEqual(dirs_text({'S', 'N', 'W', 'E'}), 'NEWS')
        self.assertEqual(dirs_text(set()), '-')


if __name__ == '__main__':
    unittest.main()
