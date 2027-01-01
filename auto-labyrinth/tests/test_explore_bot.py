"""The 100 % mode run through whole entries: a fake game around the simulated maze of test_explorer.py."""
import functools
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common  # noqa: E402,F401
import numpy as np  # noqa: E402

import test_loop_fake as fake  # noqa: E402
import laby  # noqa: E402
import explore_bot  # noqa: E402
import maze_map  # noqa: E402
from atlas import ATLASES  # noqa: E402
from maze_map import CENTRE, STEP  # noqa: E402
from test_explorer import Maze, changed  # noqa: E402

TIREL = ATLASES['tirel', 1]
LABEL = fake.PORTAL_LABEL


class LongClock(fake.Clock):
    LIMIT = 4 * 3600.0


class MazeGame(fake.Game):
    """After the free Retry the team stands in the corridor without direction buttons; with Auto on it walks back into the
    fight. `reach`: px the map can be pulled from where it opened, None = no edge; `edge`: the edge of the real map in the
    north-west. `forget`: leaving loses the walked tiles.
    `tries`: number of a tap on a pin -> 'ignored', 'lost' (connection, before the popup). `jumps_lost`: teleports after which
    the connection breaks before the label shows. `late`: s until the label of a waypoint shows. `unplaced`: pictures of the
    map, while leaving, in which the team is not found."""

    def __init__(self, maze, *, reach=None, free_retry=True, forget=False, dead_pins=(), stays=(), unread=0, drop=(), story=(),
                 rates=None, hide_label=(), tries=None, jumps_lost=(), late=0.0, unplaced=0,
                 edge=True):
        self.maze, self.reach, self.free_retry, self.forget = maze, reach, free_retry, forget
        self.dead_pins, self.stays, self.unread, self.drop = set(dead_pins), set(stays), unread, set(drop)
        self.rates, self.story, self.hide_label = rates, set(story), set(hide_label)
        self.edge = edge
        self.tries, self.jumps_lost, self.late, self.unplaced = tries or {}, set(jumps_lost), late, unplaced
        self.rate_reads = self.pin_taps = self.walked_back = 0
        self.between = self.last_way = None             # in the corridor after the free Retry
        self.retried = False
        self.view = (0.0, 0.0)
        self.maps = self.drags = self.walks = self.jumps = self.left_by = 0
        self.at_start = set(maze.walked)
        super().__init__(LongClock())

    def junction(self):
        m = self.maze
        if self.between:
            return {'screen': 'explore', 'compass': set(), 'morale': m.morale}
        label = LABEL if m.pos in m.atlas.pins and m.pos not in self.hide_label else None
        return {'screen': 'explore', 'compass': m.ways(), 'morale': m.morale, 'portal': label}

    def frame(self):
        if self.between and self.state['screen'] == 'explore':
            if not self.auto:
                self.then = None
            elif not self.then:
                self.then = self.clock.now + 2.0, None
            elif self.clock.now + 0.02 >= self.then[0]:
                self.between, self.walked_back = None, self.walked_back + 1
                self.show(self.state)
                self.leave_for(self.last_way)
        return super().frame()

    def tap_team(self, x, y, st):
        if not fake.inside((x, y), fake.START_BOX):
            return
        if self.maze.entries > 1 or self.walks:
            self.maze.enter()
        self.auto = self.retried = False
        self.between = None
        here = {'screen': 'explore', 'compass': set(), 'morale': self.maze.morale}
        self.maze.go('E')           # Auto walks the first corridor by itself
        self.maze.lost = False
        self.show({'screen': None}, 1.0, (here, 9.0, self.junction()))

    def tap_explore(self, x, y, st):
        if fake.inside((x, y), fake.MINIMAP_BOX):
            self.maps, self.view = self.maps + 1, (0.0, 0.0)
            self.show({'screen': None}, 0.3, self.map())
        else:
            super().tap_explore(x, y, st)

    def map(self):
        return {'screen': 'map', 'view': self.view}

    def walk(self, d, st):
        self.walks += 1
        self.last_way = d
        self.leave_for(d)

    def leave_for(self, d):
        before = self.maze.morale
        moved, fought = self.maze.go(d)
        if self.walks in self.drop:         # the connection breaks right after the tap
            self.show({'screen': 'connection', 'after': self.junction()})
            return
        if not moved:
            return
        walking = {'screen': 'explore', 'compass': set(), 'morale': before}
        end = {'screen': 'defeat', 'free': self.free_retry and not self.retried} if self.maze.lost else self.junction()
        if self.walks in self.story and not fought:
            end = {'screen': 'skip', 'after': end}
        self.show(walking, self.WALK, ({'screen': 'battle'}, self.BATTLE, end) if fought else end)

    def tap_connection(self, x, y, st):
        self.show({'screen': None}, 2.0, st['after'])

    def room(self):
        """What shows after a teleport."""
        here = self.junction()
        bare = dict(here, portal=None)
        if self.jumps in self.jumps_lost:
            return bare, 1.0, {'screen': 'connection', 'after': here}
        return (bare, self.late, here) if self.late else here

    def origin(self, view=None):
        (i, j), (x, y) = self.maze.pos, self.view if view is None else view
        return CENTRE[0] + x - i * STEP, CENTRE[1] + y - j * STEP

    def pins(self, view):
        x, y = self.origin(view)
        return {pin: (x + pin[0] * STEP + maze_map.PIN_DX, y + pin[1] * STEP + maze_map.PIN_DY) for pin in self.maze.atlas.pins}

    def tap_map(self, x, y, st):
        if fake.inside((x, y), fake.MAP_CLOSE_BOX):
            self.show(self.junction())
            return
        hit = [pin for pin, at in self.pins(st['view']).items() if max(abs(at[0] - x), abs(at[1] - y)) <= 12]
        if not hit or hit[0] not in self.maze.walked:
            self.forbidden.append(('map tapped beside a white pin', x, y))
            return
        self.pin_taps += 1
        trouble = self.tries.get(self.pin_taps)
        if trouble == 'lost':
            self.show({'screen': 'connection', 'after': self.junction()})
        elif hit[0] not in self.dead_pins and trouble != 'ignored':
            self.target = hit[0]
            self.show({'screen': 'popup', 'kind': 'waypoint', 'confirm': True})

    def tap_popup(self, x, y, st):
        if st['kind'] == 'waypoint' and fake.inside((x, y), fake.POPUP_CONFIRM_BOX):
            self.jumps += 1
            if self.target not in self.stays:
                self.between = None
                self.maze.pay(3)
                self.maze.stand(self.target)
            self.show({'screen': None}, 1.0, self.room())
        else:
            if st['kind'] == 'portal' and fake.inside((x, y), fake.POPUP_CONFIRM_BOX):
                self.left_by += 1
                if self.forget:
                    self.maze.walked = set(self.at_start)
            super().tap_popup(x, y, st)

    def tap_retry_popup(self, x, y, st):
        if fake.inside((x, y), fake.RETRY_POP_CONFIRM_BOX) and st.get('free'):
            self.maze.lost, self.retried, self.between = False, True, True
            self.show(self.junction())
        else:
            super().tap_retry_popup(x, y, st)

    def tap_defeat(self, x, y, st):
        if fake.inside((x, y), fake.LEAVE_BOX):
            self.maze.lost = False
        super().tap_defeat(x, y, st)

    def drag(self, x0, y0, x1, y1):
        if self.state.get('screen') != 'map':
            self.forbidden.append(('drag outside the map', x0, y0))
            return
        frame = np.zeros((1, 960), np.uint8)
        if not all(maze_map.free(frame, *at, 5) for at in ((x0, y0), (x1, y1))):
            self.forbidden.append(('drag over a button', x0, y0, x1, y1))
        if any(np.hypot(at[0] - x0, at[1] - y0) < 30 for at in self.pins(self.view).values()):
            self.forbidden.append(('drag held on a pin', x0, y0))
        self.drags += 1
        x, y = self.view[0] + x1 - x0, self.view[1] + y1 - y0
        if self.reach is not None:
            x, y = (max(-self.reach, min(self.reach, v)) for v in (x, y))
        if self.edge:
            x, y = (v if v < was else max(was, min(v, v + most - at))
                    for v, was, most, at in zip((x, y), self.view, (450.0, 442.0), self.origin((x, y))))
        self.view = x, y
        self.show(self.map())


class MazeWindow(fake.FakeWindow):
    def drag(self, x0, y0, x1, y1, before_down=None):
        if before_down:
            before_down()
        self.game.drag(x0, y0, x1, y1)


class MazeVision(fake.FakeVision):
    def explore_rate(self, img):
        g = self.game
        if img.state['screen'] != 'map':
            return None
        g.rate_reads += 1
        return g.rates(g.rate_reads, g.maze.rate()) if g.rates else g.maze.rate()

    def forget_names(self):
        pass


class FakeMaps:
    def __init__(self, game):
        self.game = game

    def read(self, img, atlas, opened=True):
        g = self.game
        if g.unread:
            g.unread -= 1
            return None
        view = img.state['view']
        state = g.maze.state()
        state.origin = g.origin(view)
        for kind in ('walked', 'fresh', 'unread', 'missing', 'extra'):
            setattr(state, kind, maze_map.in_sight(img, state, getattr(state, kind)))
        state.reached = g.maze.walked & atlas.pins
        state.doors = {door: now for door, now in state.doors.items() if maze_map.in_sight(img, state, {door[0]})}
        if opened and view == (0.0, 0.0):
            state.walked.add(state.pos)
        else:
            state.pos = None
        if g.unplaced and g.retried:
            g.unplaced, state.pos = g.unplaced - 1, None
        return state

    def white(self, img, at):
        pins = self.game.pins(img.state['view'])
        if at[1] < 20 + 3:
            return False                    # cut off
        return any(pin in self.game.maze.walked and np.hypot(x - at[0], y - at[1]) <= 3 for pin, (x, y) in pins.items())


def play(g, tap_offset=False):
    return fake.run_bot(g, tap_offset=tap_offset, window=MazeWindow(g), vision=MazeVision(g),
                        make=functools.partial(explore_bot.ExploreBot, maps=FakeMaps(g)), mode='explore')


def run(maze, tap_offset=False, **game):
    g = MazeGame(maze, **game)
    return g, *play(g, tap_offset)


class ExploreTests(unittest.TestCase):
    def assert_done(self, g, bot, note=None):
        self.assertEqual((bot.outcome, g.maze.rate(), g.forbidden), ('done', 100, []), (note, bot.result))

    def test_the_whole_area_with_lost_battles(self):
        entries = set()
        for seed in range(6):
            g, bot, logs = run(Maze(TIREL, seed), tap_offset=seed % 2)
            self.assert_done(g, bot, seed)
            self.assertEqual(bot.entries, g.maze.entries)
            entries.add(bot.entries)
        self.assertGreater(max(entries), 1)

    def ended(self, result, g, bot, outcome='stopped'):
        self.assertEqual((bot.outcome, bot.result.split()[0].removesuffix('image'), g.forbidden), (outcome, result, []))

    def test_trouble_on_the_way(self):
        for name, game in {'the map hardly moves': dict(reach=100), 'the map does not move': dict(reach=0),
                           'map not read at first': dict(unread=5),
                           'lost connections': dict(drop=(2, 6, 11)), 'story scenes': dict(story=(1, 4, 7, 9)),
                           'no free Retry': dict(free_retry=False),
                           'a waypoint without an answer': dict(dead_pins=[(-6, -18)]),
                           'a teleport that leaves the team where it was': dict(stays=[(-6, -18)])}.items():
            for seed in range(4):
                with self.subTest(name, seed=seed):
                    self.assert_done(*run(Maze(TIREL, seed), **game)[:2])

    def test_covered_tiles_odd_stops_and_a_maze_that_differs_a_little(self):
        for seed in range(4):
            with self.subTest(seed=seed):
                self.assert_done(*run(Maze(TIREL, seed, extra_stops=0.05, misread=0.05), tap_offset=True)[:2])
                self.assert_done(*run(Maze(changed(TIREL, seed, lacking=1, added=1), seed, known=TIREL))[:2])

    def test_nothing_left_looks_once_and_leaves_without_a_battle(self):
        g, bot, _ = run(Maze(TIREL, 1, walked=TIREL.tiles, locked={}))
        self.assert_done(g, bot)
        self.assertEqual((bot.battles, g.walks, bot.entries, g.left_by), (0, 0, 1, 1))

    def test_one_reading_of_100_percent_is_not_believed(self):
        g, bot, _ = run(Maze(TIREL, 1, losses=False), rates=lambda n, true: 100 if n % 2 else true)
        self.assert_done(g, bot)
        g, bot, _ = run(Maze(TIREL, 1, losses=False), rates=lambda n, true: 100 if n < 9 else true)
        self.assert_done(g, bot)

    def test_explore_rate_never_read(self):
        g, bot, _ = run(Maze(TIREL, 2), rates=lambda n, true: None)
        self.assert_done(g, bot)
        self.assertIn('rate=?', bot.result)

    def test_a_door_that_never_opens_ends_partly_outside(self):
        g, bot, _ = run(Maze(TIREL, 3, locked={((-2, -14), 'E'): None}, losses=False))
        self.ended('done_partly', g, bot)
        self.assertEqual(g.maze.reachable() - g.maze.walked, set())
        self.assertEqual(g.state['screen'], 'area_select')

    def test_lost_tiles_after_leaving_stop_the_run(self):
        g, bot, _ = run(Maze(TIREL, 3), forget=True)
        self.ended('err_progress_lost', g, bot, 'failed')
        self.assertEqual(bot.entries, 2)

    def test_three_entries_without_a_new_tile_stop_the_run(self):
        maze = Maze(TIREL, 1, walked=TIREL.pins | {(1, -1), (2, -2)})
        real = maze.go

        def strong(way):
            if way == 'E' and maze.pos == maze.atlas.entry:
                return real(way)
            maze.lost = True
            return True, True
        maze.go = strong
        g, bot, _ = run(maze)
        self.ended('done_no_progress', g, bot)
        self.assertEqual(bot.entries, 3)

    def test_a_loss_before_the_first_waypoint_goes_on_until_leave(self):
        maze, fights = Maze(TIREL, 1, losses=False), []
        real = maze.go

        def weak(way):
            if maze.pos == (2, -2) and len(fights) < 2:
                fights.append(way)
                maze.lost = True
                return True, True
            return real(way)
        maze.go = weak
        g, bot, logs = run(maze)
        self.assert_done(g, bot)
        self.assertTrue(fake.logged(logs, 'log_no_waypoint_yet'))
        self.assertTrue(fake.logged(logs, 'log_leave_paid'))
        self.assertEqual((bot.losses, bot.entries), (2, 2))

    def test_no_portal_label_anywhere_stops_the_run(self):
        g, bot, _ = run(Maze(TIREL, 3), hide_label=TIREL.pins)
        self.ended('err_no_portal', g, bot, 'failed')

    def lost_on_the_second_leg(self, pins=((-6, -18),), **game):
        """The team sets out from (-5, -1) and loses; only `pins` are entered. -> (game, bot, log)"""
        maze = Maze(TIREL, 1, losses=False, walked=pins, locked={})
        real, lost = maze.go, []

        def go(way):
            if not lost and maze.pos not in (maze.atlas.entry, (2, -2)) and maze.pos not in maze.atlas.pins:
                lost.append(way)
                maze.lost = True
                return True, True
            return real(way)
        maze.go = go
        g, bot, logs = run(maze, **game)
        self.assertTrue(lost)
        return g, bot, logs

    def test_trouble_while_leaving_still_leaves_by_the_only_waypoint(self):
        for name, game in {'nothing in the way': {}, 'a tap on the pin that is not answered': dict(tries={1: 'ignored'}),
                           'two of them': dict(tries={1: 'ignored', 2: 'ignored'}),
                           'the connection lost at the pin': dict(tries={1: 'lost', 2: 'lost', 3: 'lost', 4: 'lost'}),
                           'the connection lost before the label shows': dict(jumps_lost=(1,)),
                           'a label that shows late': dict(late=4.0), 'a label later than the wait': dict(late=7.0),
                           'the team not found on the map': dict(unplaced=2), 'nor the next times': dict(unplaced=99)}.items():
            with self.subTest(name):
                g, bot, logs = self.lost_on_the_second_leg(**game)
                self.assert_done(g, bot)
                self.assertEqual((g.walked_back, bot.losses, g.left_by), (0, 1, 2))
                self.assertFalse(fake.logged(logs, 'log_leave_paid'))

    def test_a_waypoint_that_never_answers_is_given_up_after_three_tries(self):
        g, bot, _ = self.lost_on_the_second_leg(dead_pins=[(-6, -18)])
        self.ended('err_no_portal', g, bot, 'failed')
        self.assertEqual(g.pin_taps, 3)

    def test_lost_on_a_leg_that_started_at_a_waypoint(self):
        """The team is not at that waypoint any more: no wait for its label while Auto is on."""
        for seed in range(12):
            maze, real = Maze(TIREL, seed, losses=False, walked=TIREL.pins), None
            real, lost = maze.go, []

            def go(way, maze=maze, real=real, lost=lost):
                if not lost and maze.pos in maze.atlas.pins - {maze.atlas.entry}:
                    lost.append(way)
                    maze.lost = True
                    return True, True
                return real(way)
            maze.go = go
            g, bot, logs = run(maze)
            self.assert_done(g, bot, seed)
            self.assertTrue(lost)
            self.assertEqual((g.walked_back, bot.losses), (0, 1))

    def test_100_percent_reached_just_before_a_lost_battle_ends_the_run(self):
        for free, unplaced in ((True, 0), (True, 9), (False, 0)):
            maze, last = Maze(TIREL, 1, losses=False, walked=TIREL.tiles - {(0, -4)}, locked={}), (0, -4)
            real = maze.go

            def go(way, maze=maze, real=real):
                before = maze.rate()
                got = real(way)
                if maze.rate() == 100 > before:
                    maze.lost, maze.pos = True, last
                    return True, True
                return got
            maze.go = go
            g, bot, _ = run(maze, free_retry=free, unplaced=unplaced)
            self.assert_done(g, bot)
            self.assertEqual((bot.losses, bot.entries), (1, 1 if free else 2))      # after Leave only the next map tells

    def test_lost_right_beside_the_only_waypoint(self):
        """The map shows the team on it, but there is no label: a teleport to the same waypoint helps."""
        for late in (0.0, 5.0, 8.0):
            maze = Maze(TIREL, 1, losses=False, walked=[(-1, 1)], locked={})
            real, lost = maze.go, []

            def go(way, maze=maze, real=real, lost=lost):
                if not lost and maze.pos == (2, -2):
                    lost.append(way)
                    maze.pos, maze.lost = (-1, 1), True
                    return True, True
                return real(way)
            maze.go = go
            g, bot, _ = run(maze, late=late)
            self.assert_done(g, bot, late)
            self.assertEqual((bot.losses, g.walked_back), (1, 0))

    def test_a_label_seen_now_and_then_does_not_keep_the_tool_waiting(self):
        g = MazeGame(Maze(TIREL, 1, walked=TIREL.tiles, locked={}))
        vision = MazeVision(g)
        real = vision.portal_label
        vision.portal_label = lambda img: real(img) if img.state['n'] % 3 == 0 else None
        fake.run_bot(g, window=MazeWindow(g), vision=vision,
                     make=functools.partial(explore_bot.ExploreBot, maps=FakeMaps(g)), mode='explore')
        self.assertLess(g.maps, 12)
        self.assertEqual(g.forbidden, [])

    def test_a_direction_that_answers_only_later_is_tried_again(self):
        for ignored, outcome in ((3, 'done'), (10 ** 6, 'stopped')):
            g = MazeGame(Maze(TIREL, 1, losses=False))
            walk, taps = g.walk, []

            def deaf(d, st, g=g, walk=walk, taps=taps, ignored=ignored):
                if g.maze.pos == (2, -2) and d == 'N' and len(taps) < ignored:
                    taps.append(d)
                else:
                    walk(d, st)
            g.walk = deaf
            bot, _ = play(g)
            self.assertEqual((bot.outcome, len(taps), g.forbidden), (outcome, min(ignored, 2 * laby.TAPS), []), bot.result)

    def test_pausing_and_lost_taps_do_not_give_up_what_is_left(self):
        g = MazeGame(Maze(TIREL, 2, losses=False))
        show, pauses = g.junction, []
        bots = []

        def junction():
            if g.walks and len(pauses) < 12:
                pauses.append(g.walks)
                bots[0].request_pause()
            return show()
        g.junction = junction
        real = explore_bot.ExploreBot.pause_point

        def resumed(bot):
            bots[:] = [bot]
            if bot.pause_requested:
                bot._pause.clear()
                bot.explorer.leg = None
                bot.explorer.lose_place()
                bot.forget_plan()
                bot.drop_jump()
            return real(bot)
        with mock.patch.object(explore_bot.ExploreBot, 'pause_point', resumed):
            bot, _ = play(g)
        self.assert_done(g, bot)

    def test_a_direction_whose_taps_are_always_swallowed_stops_the_run(self):
        g = MazeGame(Maze(TIREL, 1, losses=False))
        g.walk = lambda d, st: g.show({'screen': 'skip', 'after': g.junction()})
        bot, _ = play(g)
        self.ended('err_stuck', g, bot, 'failed')
        self.assertEqual(sum(s == 'explore' and not fake.inside((x, y), fake.MINIMAP_BOX) and not fake.inside((x, y), fake.AUTO_BOX)
                             for x, y, s, _ in g.taps), explore_bot.LOST_TAPS)

    def test_a_waypoint_popup_of_the_player_is_cancelled(self):
        g = MazeGame(Maze(TIREL, 1))
        bot = explore_bot.ExploreBot(MazeWindow(g), laby.Settings(mode='explore'), vision=MazeVision(g), maps=FakeMaps(g))
        for how in (bot.drop_jump, bot.free_retry_used, bot.start_afresh):
            bot.jump, bot.pin_tapped = explore_bot.Jump((-6, -18), 10), True
            how()
            self.assertEqual((bot.jump, bot.pin_tapped), (None, False))
        bot.exiting, bot.jump, bot.pin_tapped = False, explore_bot.Jump((-6, -18), 10, sent=True), True
        bot.start_afresh()
        self.assertTrue(bot.jump.looked and bot.pin_tapped)

    def test_a_pause_while_leaving_holds_before_the_next_entry(self):
        held = []

        class Pausing(explore_bot.ExploreBot):
            def pause_point(self):
                if self.entries == 2 and not held:
                    held.append((g.state['screen'], g.maze.entries, self.entered))
                return False
        g = MazeGame(Maze(TIREL, 1))
        fake.run_bot(g, window=MazeWindow(g), vision=MazeVision(g), make=functools.partial(Pausing, maps=FakeMaps(g)),
                     mode='explore')
        self.assertEqual(held, [('area_select', 1, False)])

    def test_another_maze_stops_the_run(self):
        g, bot, _ = run(Maze(changed(TIREL, 5, lacking=4, added=6), 5, known=TIREL, losses=False))
        self.ended('err_map_changed', g, bot, 'failed')

    def test_a_map_that_is_never_read_stops_the_run(self):
        g, bot, _ = run(Maze(TIREL, 1), unread=10 ** 6)
        self.ended('err_map_lost', g, bot, 'failed')
        self.assertEqual(g.walks, 0)

    def test_back_outside_by_another_hand_stops_the_run(self):
        g = MazeGame(Maze(TIREL, 1, losses=False))
        walk = g.walk
        g.walk = lambda d, st: walk(d, st) if g.walks < 2 else g.show({'screen': 'area_select'})
        bot, _ = play(g)
        self.ended('err_left_early', g, bot, 'failed')

    def test_a_new_entry_resets_everything_set_for_one_entry(self):
        g = MazeGame(Maze(TIREL, 1))
        bot = explore_bot.ExploreBot(MazeWindow(g), laby.Settings(mode='explore'), vision=MazeVision(g), maps=FakeMaps(g))
        names = ('plan', 'way', 'jump', 'map_opened', 'sure', 'fights', 'ending', 'exit_looks', 'bad_pins', 'odd_stop', 'kept',
                 'map_edges', 'missed', 'unlabelled', 'under_way', 'lost_taps', 'pin_tapped',
                 'retried', 'exiting', 'entered', 'camped')
        fresh = {name: getattr(bot, name) for name in names}
        for name in names:
            setattr(bot, name, 'used')
        bot.reset_entry()
        self.assertEqual({name: getattr(bot, name) for name in names}, fresh)

    def test_an_area_with_objects_to_tap_is_refused(self):
        with mock.patch.object(explore_bot, 'ATLASES', {('tirel', 1): ATLASES['nixied', 1]}), self.assertRaises(ValueError):
            explore_bot.ExploreBot(None, laby.Settings(), vision=MazeVision(None), maps=object())


if __name__ == '__main__':
    unittest.main()
