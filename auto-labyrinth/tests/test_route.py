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
        for route in routes.ROUTES.values():
            for a, b in zip(route, route[1:]):
                self.assertNotEqual(a.ways, b.ways)


class TrackerTests(unittest.TestCase):
    def test_moves_on_only_after_advance(self):
        r = RouteTracker()
        self.assertEqual(r.check({'N', 'W'}).go, 'N')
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
        self.assertFalse(r.wants_talk(True))

    def test_after_last_step_expects_boss_then_portal(self):
        r = RouteTracker()
        for step in TIREL_AREA1:
            r.check(step.ways)
            r.advance()
        self.assertTrue(r.done)
        self.assertIsNone(r.step)
        with self.assertRaises(RouteUnexpected):
            r.check({'N', 'S'})
        with self.assertRaises(RouteUnexpected):
            r.advance()

    def test_dirs_text(self):
        self.assertEqual(dirs_text({'S', 'N', 'W', 'E'}), 'NEWS')
        self.assertEqual(dirs_text(set()), '-')

    def test_moved_on_only_at_the_next_stop(self):
        every = [frozenset(d for k, d in enumerate('NEWS') if n >> k & 1) for n in range(16)]
        r = RouteTracker()
        while not r.done:
            following = None if r.index == r.total - 1 else r.steps[r.index + 1].ways
            self.assertEqual(r.last_leg, following is None)
            for ways in every:
                for portal in (True, False):
                    asked = []
                    got = r.moved_on(ways, lambda: asked.append(1) or portal)
                    if ways == r.step.ways:
                        want = False
                    else:
                        want = True if ways == following or following is None and portal else None
                    self.assertIs(got, want, (r.index, ways, portal))
                    self.assertEqual(bool(asked), following is None and want is not False)
            r.advance()
        self.assertFalse(r.last_leg)


if __name__ == '__main__':
    unittest.main()
