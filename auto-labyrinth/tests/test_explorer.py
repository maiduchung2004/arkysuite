"""The decisions of the 100 % mode played in a simulated maze: the rules of the game seen so far, lost battles included."""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common  # noqa: E402,F401
from atlas import ATLASES, STEPS, Atlas, step  # noqa: E402
import explorer  # noqa: E402
from explorer import OPPOSITE, Explorer, edge  # noqa: E402
from maze_map import MapState  # noqa: E402

TIREL, NIXIED = ATLASES['tirel', 1], ATLASES['nixied', 1]
LOSS = (0, 0.0), (-30, 0.02), (-49, 0.12), (-99, 0.45)      # Morale at least -> assumed chance to lose one battle


class Maze:
    """The team stops at every tile that is not a straight corridor and at every object. A locked door shows its button.
    Monsters come back with every entry; a lost battle leaves the team on the tile before it."""

    def __init__(self, atlas, seed, known=None, walked=(), locked=None, silent=(), losses=True, extra_stops=0.0, misread=0.0):
        self.atlas, self.known, self.random = atlas, (known or atlas).tiles, random.Random(seed)
        self.tiles, self.link = atlas.tiles, {a: b for pair in atlas.pairs for a, b in (pair, pair[::-1])}
        self.locked = dict(atlas.doors if locked is None else locked)
        self.silent, self.losses, self.extra_stops, self.misread = set(silent), losses, extra_stops, misread
        self.walked = {atlas.entry, *walked}
        self.battles = self.entries = self.looks = 0
        self.enter()

    def enter(self):
        self.pos, self.morale, self.lost = self.atlas.entry, 50, False
        self.cleared = {self.pos}
        self.entries += 1

    def ways(self, tile=None):
        return {way for way in STEPS if step(self.pos if tile is None else tile, way) in self.tiles}

    def pay(self, n):
        self.morale = max(-50, self.morale - n)

    def stand(self, tile):
        self.pos = tile
        self.walked.add(tile)
        self.cleared.add(tile)
        if tile in self.atlas.statues:
            self.open(tile)

    def open(self, key):
        self.locked = {door: by for door, by in self.locked.items() if by != key}

    def go(self, way):
        """(moved, fought)."""
        if step(self.pos, way) not in self.tiles or edge(self.pos, way) in self.locked:
            return False, False
        fought = False
        while True:
            tile = step(self.pos, way)
            self.pay(1)
            if tile not in self.cleared and self.random.random() < 0.3:
                self.pay(6)
                self.battles, fought = self.battles + 1, True
                if self.losses and self.random.random() < next(p for least, p in LOSS if self.morale >= least):
                    self.lost = True
                    return True, True
            self.stand(tile)
            stops = self.atlas.keys | self.atlas.pins | self.atlas.merchants | set(self.link)
            if (self.ways() != {way, OPPOSITE[way]} or tile in stops or edge(tile, way) in self.locked
                    or self.random.random() < self.extra_stops):
                return True, fought

    def state(self):
        """What maze_map.py would read, some tiles covered."""
        self.looks += 1
        unread = {t for t in self.tiles if self.random.random() < self.misread and t != self.pos}
        seen = self.tiles & self.known - unread
        return MapState(self.pos, walked=self.walked & seen, fresh=seen - self.walked, unread=unread & self.known,
                        missing=self.known - self.tiles, extra=self.tiles - self.known - unread,
                        doors={door: 'locked' if door in self.locked else 'open' for door in self.atlas.doors
                               if self.random.random() >= self.misread})

    def rate(self):
        return 100 * len(self.walked & self.tiles) // len(self.tiles)

    def reachable(self):
        """Tiles any strategy could walk."""
        locked = dict(self.locked)
        while True:
            seen = {self.atlas.entry} | self.atlas.pins & self.walked
            todo = list(seen)
            while todo:
                tile = todo.pop()
                near = [step(tile, way) for way in self.ways(tile) if edge(tile, way) not in locked]
                for other in (*near, self.link.get(tile, tile)):
                    if other not in seen:
                        seen.add(other)
                        todo.append(other)
            left = {door: key for door, key in locked.items() if key not in seen or key in self.silent}
            if left == locked:
                return seen
            locked = left


def play(maze, atlas=None, limit=4000):
    """Plays until the explorer ends. -> (explorer, end code, decisions taken with a wrong place)."""
    x, wrong = Explorer(atlas or maze.atlas), 0
    x.lose_place(maze.ways())
    for _ in range(limit):
        if maze.lost:
            maze.lost = False
            x.ways_now = maze.ways()
            x.see_map(maze.state())
            if x.entry_lost():
                return x, 'stuck', wrong
            assert x.exit_pin() in maze.walked & maze.atlas.pins | {None}
            maze.enter()
            x.new_entry()
            x.lose_place(maze.ways())
        act = x.decide()
        wrong += x.pos is not None and x.pos != maze.pos
        if act[0] == 'end':
            return x, act[1], wrong
        if act[0] == 'look':
            x.see_map(maze.state(), maze.rate() if act[1] == 'all' or not x.left() else None)
        elif act[0] == 'go':
            before = maze.morale
            moved, fought = maze.go(act[1])
            if not moved:
                x.no_move(act[1])
                continue
            x.set_out(act[1])
            if not maze.lost:
                x.arrived(maze.ways(), spent=None if fought or maze.morale <= -50 else before - maze.morale)
        elif act[0] == 'teleport':
            assert act[1] in maze.walked & maze.atlas.pins, act
            maze.pay(3)
            maze.stand(act[1])
            x.landed(act[1], maze.ways())
        elif act[0] == 'gate':
            maze.pay(1)
            gate = maze.pos
            maze.stand(maze.link.get(gate, gate))
            x.lose_place(maze.ways())
            x.see_map(maze.state())
            x.gate_result(gate, x.pos)
        elif act[0] == 'key':
            if act[1] not in maze.silent:
                maze.open(act[1])
            x.key_result(act[1], act[1] not in maze.silent)
    return x, 'endless', wrong


def changed(atlas, seed, lacking=0, added=0):
    """The game's maze with a few tiles more or less than the Atlas."""
    r = random.Random(seed)
    fixed = atlas.pins | atlas.merchants | atlas.keys | atlas.statues | {atlas.entry} | {g for p in atlas.pairs for g in p} | {
        t for tile, way in atlas.doors for t in (tile, step(tile, way))}
    tiles = set(atlas.tiles)
    ends = [t for t in sorted(tiles - fixed) if len(atlas.ways(t)) == 1]
    tiles -= set(r.sample(ends, min(lacking, len(ends))))
    spots = [u for t in sorted(tiles) for way in STEPS for u in [step(t, way)]
             if u not in tiles and sum(step(u, w) in tiles for w in STEPS) == 1]
    tiles |= set(r.sample(spots, added))
    game = Atlas.__new__(Atlas)
    for name in ('title', 'legs', 'pins', 'doors', 'pairs', 'merchants', 'statues', 'entry', 'keys'):
        object.__setattr__(game, name, getattr(atlas, name))
    object.__setattr__(game, 'tiles', frozenset(tiles))
    return game


class ExplorerTests(unittest.TestCase):
    def assert_all_walked(self, maze, x, end, wrong, note):
        self.assertEqual((end, maze.rate(), wrong), ('done', 100, 0), (note, len(x.left())))

    def test_every_tile_is_walked_from_the_entrance(self):
        for atlas in (TIREL, NIXIED):
            for seed in range(15):
                maze = Maze(atlas, seed)
                self.assert_all_walked(maze, *play(maze), (atlas.title, seed))

    def test_goes_on_from_what_is_walked_and_open_already(self):
        walked = {t for t in TIREL.tiles if t[0] >= -6} - {(-1, -15)}
        for seed in range(15):
            maze = Maze(TIREL, seed, walked=walked, locked={})
            self.assert_all_walked(maze, *play(maze), seed)

    def test_nothing_left_ends_without_a_step(self):
        maze = Maze(TIREL, 1, walked=TIREL.tiles, locked={})
        x, end, _ = play(maze)
        self.assertEqual((end, maze.battles, maze.morale), ('done', 0, 50))

    def test_covered_tiles_and_odd_stops(self):
        for atlas in (TIREL, NIXIED):
            for seed in range(8):
                maze = Maze(atlas, seed, extra_stops=0.05, misread=0.1)
                self.assert_all_walked(maze, *play(maze), (atlas.title, seed))

    def test_a_stone_that_does_not_answer_ends_partly(self):
        for seed in range(5):
            maze = Maze(NIXIED, seed, silent=[(4, -26)], losses=False)
            x, end, wrong = play(maze)
            self.assertEqual((end, wrong), ('partly', 0))
            self.assertEqual(maze.reachable() - maze.walked, set())
            self.assertTrue(x.left())

    def test_a_door_that_never_opens_ends_partly(self):
        maze = Maze(TIREL, 3, locked={((-2, -14), 'E'): None}, losses=False)
        x, end, _ = play(maze)
        self.assertEqual(end, 'partly')
        self.assertEqual(maze.reachable() - maze.walked, set())

    def test_a_maze_that_differs_a_little_is_corrected(self):
        for atlas in (TIREL, NIXIED):
            for seed in range(10):
                game = changed(atlas, seed, lacking=1, added=1)
                maze = Maze(game, seed, atlas, losses=False)
                x, end, _ = play(maze, atlas)
                self.assertIn(end, ('done', 'partly', 'changed'), (atlas.title, seed))
                if end == 'done':
                    self.assertEqual(maze.rate(), 100)

    def test_a_changed_maze_stops_the_run(self):
        ends = {play(Maze(changed(TIREL, seed, added=12), seed, TIREL, losses=False), TIREL)[1] for seed in range(5)}
        self.assertEqual(ends, {'changed'})

    def test_three_lost_entries_in_a_row_without_anything_new(self):
        x = Explorer(TIREL)
        self.assertEqual([x.entry_lost() for _ in range(2)], [False, False])
        x.walked_ever.add((0, 0))
        self.assertFalse(x.entry_lost())
        x.new_entry()
        self.assertEqual([x.entry_lost() for _ in range(3)], [False, False, True])

    def test_an_entry_whose_last_leg_was_not_read_counts_one_entry_later(self):
        x = Explorer(TIREL)
        self.assertEqual([x.entry_lost(sure=False) for _ in range(4)], [False, False, False, True])
        x = Explorer(TIREL)
        self.assertEqual([x.entry_lost(sure) for sure in (True, False, True)], [False, False, True])
        x = Explorer(TIREL)
        self.assertEqual([x.entry_lost(sure) for sure in (True, True, False)], [False, False, False])
        x.walked_ever.add((0, 0))               # the next entry shows that the unread leg did walk something
        self.assertFalse(x.entry_lost())
        x.new_entry()
        self.assertEqual((x.stale, [x.entry_lost() for _ in range(3)]), (0, [False, False, True]))

    def test_a_higher_explore_rate_is_something_new(self):
        """Tiles of a leg nobody read may lie outside every map opened since."""
        x = Explorer(TIREL)
        state = MapState((0, 0), walked={(0, 0)})
        x.see_map(state, 10)
        self.assertEqual([x.entry_lost(sure=False) for _ in range(3)], [False, False, False])
        x.new_entry()
        x.see_map(state, 15)
        self.assertFalse(x.entry_lost(sure=False))
        self.assertEqual((x.stale, x.unsure), (0, False))
        x.new_entry()
        x.see_map(state, 12)            # a lower one is not
        self.assertEqual([x.entry_lost() for _ in range(3)], [False, False, True])

    def test_asking_again_without_a_leg_in_between_gives_nothing_up(self):
        x = Explorer(TIREL)
        x.see_map(MapState((2, -2), walked={(0, 0), (1, -1), (2, -2)}))
        plan = x.decide()
        self.assertEqual([x.decide() for _ in range(10)], [plan] * 10)
        plans = []
        for _ in range(explorer.GOAL_TRIES + 1):        # legs that bring nothing do
            x.legs += 1
            plans.append(x.decide())
        self.assertNotEqual(plans[-1], plan)

    def test_not_found_on_the_map(self):
        x = Explorer(TIREL)
        for _ in range(explorer.LOST_LIMIT):
            self.assertEqual(x.decide(), ('look', 'position'))
            x.not_placed()
        self.assertEqual(x.decide()[:2], ('end', 'lost'))

    def test_a_new_entry_brings_the_monsters_back_and_keeps_the_map(self):
        x = Explorer(NIXIED)
        x.see_map(MapState((0, 0), walked={(0, 0), (-1, 1), (1, -1)}, doors={((-2, 0), 'S'): 'locked'}))
        x.used.add((4, -26))
        x.new_entry()
        self.assertEqual((x.pos, x.walked_now), (None, set()))
        self.assertEqual(x.walked_ever, {(0, 0), (-1, 1), (1, -1)})
        self.assertEqual((x.doors, x.used), ({((-2, 0), 'S'): 'locked'}, {(4, -26)}))

    def test_leaves_by_the_waypoint_nearest_to_what_is_left(self):
        x = Explorer(TIREL)
        x.see_map(MapState((0, 0), walked=TIREL.tiles - {(-15, -11)}))
        self.assertEqual(x.exit_pin(), (-10, -6))
        self.assertNotEqual(x.exit_pin(without=[(-10, -6)]), (-10, -6))
        self.assertIsNone(x.exit_pin(without=TIREL.pins))


if __name__ == '__main__':
    unittest.main()
