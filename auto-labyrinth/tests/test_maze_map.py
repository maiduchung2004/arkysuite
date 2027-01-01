import os
import sys
import unittest
from unittest.mock import patch

import numpy as np

import _common  # noqa: F401
import atlas
import explore_bot
import laby
import maze_map
from base_layout import load_frame

CALIB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'calib')
NATIVE = 'epic_seven_1.0.1057'
ALL_SIZES = ('960x540', '1280x720', '1440x810', '1600x900', '1920x1080', '1440x1080', '1512x1080', '1620x1080', '1726x1080',
             '1728x1080', '1800x1080', '2160x1080', '2340x1080', '2400x1080', '2520x1080')
STEAM_SIZES = ('960x540', '1280x720', '1440x810', '1920x1080')
TIREL, NIXIED = atlas.ATLASES['tirel', 1], atlas.ATLASES['nixied', 1]
TIREL_LOCK, TIREL_BOSS_DOOR = ((-1, -5), 'E'), ((-11, -7), 'S')
# Seen by eye, and the Explore Rate on the picture agrees: 2 of 46 tiles = 4 %, 4 = 8 %, all = 100 %.
ENTERED = {(-1, 1), (0, 0)}
FIRST_JUNCTION = ENTERED | {(1, -1), (2, -2)}
# Explore Rate 98 %: the gate beside the start and the one behind the north stone are left.
NIXIED_98 = NIXIED.tiles - {(0, 2), (6, -24)}


def picture(*name):
    img = load_frame(os.path.join(CALIB, *name))
    if img is None:
        raise unittest.SkipTest(f'missing {"/".join(name)}')
    return img


class AtlasTest(unittest.TestCase):
    def test_every_area_is_sound(self):
        self.assertEqual({key: len(a.tiles) for key, a in atlas.ATLASES.items()}, {('tirel', 1): 46, ('nixied', 1): 184})
        self.assertEqual(TIREL.title, laby.AREA_NAME)
        self.assertEqual(TIREL.ways((-1, -5)), frozenset('NEWS'))
        self.assertEqual(TIREL.ways((-4, -8)), frozenset('S'))
        self.assertEqual(TIREL.doors, {TIREL_LOCK: (-4, -8), TIREL_BOSS_DOOR: None})
        self.assertEqual((len(NIXIED.pins), len(NIXIED.doors), len(NIXIED.pairs)), (17, 13, 5))

    def test_the_fixed_route_runs_along_the_corridors(self):
        """Every stop of the route has exactly the corridors the route expects, doors included."""
        at, stops, going = (0, 0), [], 'E'
        for stop in laby.routes.TIREL_AREA1:
            while TIREL.ways(at) in (frozenset('NS'), frozenset('EW')) or at == (0, 0):
                at = atlas.step(at, going)
            self.assertEqual(TIREL.ways(at), stop.ways, at)
            stops.append(at)
            going = stop.go
            at = atlas.step(at, going)
        self.assertEqual(stops[2], (-4, -8))
        while TIREL.ways(at) == frozenset('NS') and at not in TIREL.pins:
            at = atlas.step(at, going)
        self.assertEqual(at, (-10, -6))

    def test_mistakes_in_the_data_are_refused(self):
        good = dict(title='x', legs=(((0, 0), (3, 3)),), pins=frozenset({(0, 0)}), doors={})
        atlas.Atlas(**good)
        for bad in (dict(legs=(((0, 0), (3, 2)),)), dict(pins=frozenset({(9, 9)})), dict(doors={((3, 3), 'S'): None}),
                    dict(doors={((1, 1), 'N'): None}), dict(doors={((1, 1), 'S'): (5, 5)}),
                    dict(legs=(((0, 0), (3, 3)), ((8, 8), (9, 9)))), dict(legs=(((0, 0), (3, 3)), ((4, 3), (5, 2)))),
                    dict(pairs=(((0, 0), (1, 1)), ((1, 1), (2, 2)))), dict(merchants=frozenset({(7, 7)}))):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                atlas.Atlas(**{**good, **bad})


class MapTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.maps = maze_map.MazeMap(laby.Vision().t['map_pin'])

    def check(self, state, area, pos, walked, doors):
        """No tile may be told wrong. What cannot be read must be told as unread, not as not walked."""
        self.assertIsNotNone(state)
        self.assertEqual(state.pos, pos)
        self.assertEqual(state.walked - walked, set(), 'told as walked')
        self.assertEqual(state.fresh & walked, set(), 'told as not walked')
        self.assertEqual(state.missing, set())
        self.assertEqual({d: s for d, s in state.doors.items() if doors.get(d) != s}, {})
        told = [state.walked, state.fresh, state.unread]
        self.assertEqual(sum(map(len, told)), len(set().union(*told)))
        self.assertLessEqual(set().union(*told), area.tiles)
        self.assertLessEqual(len(state.unread), 0.35 * sum(map(len, told)))

    def test_tirel_at_every_size(self):
        locked = {TIREL_LOCK: 'locked', TIREL_BOSS_DOOR: 'locked'}
        opened = dict.fromkeys(locked, 'open')
        for name, sizes, pos, walked, doors, reached in (
                ('map_tirel_area1_start', ALL_SIZES, (0, 0), ENTERED, locked, {(-1, 1)}),
                ('map_junction_nw_tirel', ALL_SIZES, (2, -2), FIRST_JUNCTION, locked, {(-1, 1)}),
                ('map_tirel_area1_waypoints', STEAM_SIZES, (0, 0), TIREL.tiles, opened, {(-1, 1), (3, -9), (-10, -6)}),
                ('map_tirel_area1_midroute', STEAM_SIZES, (-5, -1), TIREL.tiles, opened, {(-1, 1), (3, -9), (-10, -6)})):
            for size in sizes:
                with self.subTest(name=name, size=size):
                    state = self.maps.read(picture(NATIVE, f'{name}_{size}.png'), TIREL)
                    self.check(state, TIREL, pos, walked, doors)
                    self.assertLessEqual(walked & ENTERED, state.walked)
                    self.assertEqual(state.reached, reached)
                    self.assertEqual(state.doors[TIREL_LOCK], doors[TIREL_LOCK])
                    self.assertEqual(state.extra, set())

    def test_the_boss_door_of_tirel_is_read(self):
        state = self.maps.read(picture(NATIVE, 'map_junction_nw_tirel_2160x1080.png'), TIREL)
        self.assertEqual(state.doors, {TIREL_LOCK: 'locked', TIREL_BOSS_DOOR: 'locked'})

    def test_nixied_opened_and_dragged(self):
        doors, reached = {}, set()
        for k in range(1, 12):
            with self.subTest(picture=k):
                state = self.maps.read(picture('maze_nixied1', f'{k:03}.png'), NIXIED, opened=False)
                shut = {((-1, 1), 'S'): 'locked', ((5, -25), 'S'): 'locked'}
                self.check(state, NIXIED, None, NIXIED_98, {**dict.fromkeys(NIXIED.doors, 'open'), **shut})
                # Light beside the team: one false corridor tile is known in picture 10.
                self.assertEqual(state.extra, {(-2, -2)} if k == 10 else set())
                doors.update(state.doors)
                reached |= state.reached
        self.assertEqual(doors.keys(), NIXIED.doors.keys())
        self.assertEqual(reached, NIXIED.pins)
        state = self.maps.read(picture('maze_nixied1', '001.png'), NIXIED)
        self.assertEqual(state.pos, (0, 0))

    def test_pictures_of_one_visit_agree(self):
        """Walked tiles stay walked: in no picture is a tile walked that a later one of the same visit shows as fresh."""
        seen = {name: self.maps.read(picture('nixied_20261129', f'{name}.png'), NIXIED, opened=False)
                for name in ('map_entry', 'map_entry_up', 'map_v0_0', 'map_v0_220', 'map_junction')}
        for a, one in seen.items():
            self.assertIsNotNone(one, a)
            self.assertEqual(one.missing, set(), a)
            for b, other in seen.items():
                self.assertEqual(one.walked & other.fresh, set(), (a, b))
                for door in one.doors.keys() & other.doors.keys():
                    self.assertEqual(one.doors[door], other.doors[door], (a, b, door))

    def test_a_walking_team_has_no_place(self):
        state = self.maps.read(picture('nixied_20261129', 'map_entry.png'), NIXIED)
        self.assertIsNone(state.pos)
        self.assertGreater(len(state.walked), 40)

    def test_a_room_above_the_edge_is_read_by_its_colour(self):
        """The pin of a room near the top edge is out of the view."""
        img = picture('maze_nixied1', '001.png')
        whole = self.maps.read(img, NIXIED)
        x, y = whole.px((-1, 1))
        cut = np.zeros_like(img)
        up = int(y) - 30
        cut[:-up] = img[up:]
        state = self.maps.read(cut, NIXIED, opened=False)
        self.assertNotIn((-1, 1), state.reached)
        self.assertIn((-1, 1), state.walked)

    def test_a_darker_pin_does_not_make_a_walked_room_fresh(self):
        img = picture('maze_nixied1', '003.png')
        state = self.maps.read((img * 0.8).astype(np.uint8), NIXIED, opened=False)
        self.assertEqual(state.fresh & NIXIED_98, set())

    def test_low_morale_does_not_lock_a_door(self):
        """The Morale box turns red and lies over the door."""
        img, red = picture('maze_nixied1', '001.png').copy(), picture('nixied_20261129', 'map_low_morale.png')
        img[12:60, 16:90] = red[12:60, 16:90]
        self.assertNotIn(((-13, -11), 'S'), self.maps.read(img, NIXIED).doors)

    def test_a_map_still_fading_in_tells_nothing_wrong(self):
        scene = picture(NATIVE, 'junction_nesw_npc_tirel_960x540.png').astype(np.float32)
        img = picture(NATIVE, 'map_tirel_area1_waypoints_960x540.png')
        for share in (0.5, 0.56, 0.6, 0.7, 0.8, 0.9):
            with self.subTest(share=share):
                state = self.maps.read((img * share + scene * (1 - share)).astype(np.uint8), TIREL)
                if state is not None:
                    self.check(state, TIREL, (0, 0), TIREL.tiles, dict.fromkeys(TIREL.doors, 'open'))

    def test_place_needs_a_corridor_below_the_team_and_one_clear_answer(self):
        line = atlas.Atlas('x', (((0, 0), (40, 40)),), frozenset(), {})
        seen = dict.fromkeys(((k, k) for k in range(20)), maze_map.WALKED)
        self.assertIsNone(maze_map._place(seen, [], line), 'a straight corridor fits everywhere')
        tiles = dict.fromkeys(TIREL.tiles, maze_map.FRESH)
        self.assertEqual(maze_map._place(tiles, [], TIREL, (0, 0)), (0, 0))
        self.assertIsNone(maze_map._place(tiles, [], TIREL, (4, 4)))
        wrong = {(i, j): maze_map.FRESH for i in range(20, 24) for j in range(20, 24) if (i + j) % 2 == 0}
        self.assertIsNone(maze_map._place({**tiles, **wrong}, [], TIREL, (0, 0)))

    def test_another_area_or_no_map_is_refused(self):
        for name, areas in ((('maze_nixied1', '001.png'), (TIREL,)), (('maze_nixied1', '006.png'), (TIREL,)),
                            (('nixied_20261129', 'map_low_morale.png'), (TIREL,)),
                            (('maze_nixied2_new', '001.png'), (TIREL, NIXIED)), (('maze_nixied2_new', '009.png'), (TIREL, NIXIED)),
                            (('live_20261129', 'map_explored.png'), (TIREL, NIXIED)),
                            ((NATIVE, 'map_tirel_area1_start_1280x720.png'), (NIXIED,)),
                            ((NATIVE, 'map_tirel_area1_midroute_1280x720.png'), (NIXIED,)),
                            ((NATIVE, 'junction_nesw_npc_tirel_960x540.png'), (TIREL, NIXIED)),
                            ((NATIVE, 'clear_tirel_960x540.png'), (TIREL, NIXIED))):
            img = picture(*name)
            for area in areas:
                for opened in (True, False):
                    with self.subTest(name=name, area=area.title, opened=opened):
                        self.assertIsNone(self.maps.read(img, area, opened))

    def test_a_changed_map_is_noticed(self):
        """Master maps with a corridor too many or too few against a real picture."""
        img = picture(NATIVE, 'map_tirel_area1_waypoints_1280x720.png')
        longer = atlas.Atlas(TIREL.title, (*TIREL.legs, ((2, -2), (7, 3))), TIREL.pins, TIREL.doors)
        state = self.maps.read(img, longer)
        self.assertEqual(state.missing, {(3, -1), (4, 0), (5, 1), (6, 2), (7, 3)})
        shorter = atlas.Atlas(TIREL.title, tuple(leg for leg in TIREL.legs if leg[0] != (-4, -8)) + (((1, -3), (2, -2)),
                              ((-1, -5), (1, -3))), TIREL.pins, {})
        state = self.maps.read(img, shorter)
        self.assertEqual(state.extra, {(-2, -6), (-3, -7), (-4, -8)})

    def test_a_drag_starts_on_empty_ground_and_brings_the_rest_in_sight(self):
        for name, sizes in (('map_junction_nw_tirel', ALL_SIZES), ('map_tirel_area1_start', ALL_SIZES),
                            ('map_tirel_area1_waypoints', STEAM_SIZES), ('map_tirel_area1_midroute', STEAM_SIZES)):
            for size in sizes:
                with self.subTest(name=name, size=size):
                    img = picture(NATIVE, f'{name}_{size}.png')
                    state = self.maps.read(img, TIREL)
                    hidden = TIREL.tiles - maze_map.in_sight(img, state, TIREL.tiles)
                    self.assertIn((-6, -18), hidden)
                    for points, room in (([state.px(t) for t in hidden], maze_map.TILE_ROOM),
                                         ([maze_map.pin_at(state, (-6, -18))], explore_bot.PIN_ROOM)):
                        (x, y), (dx, dy) = maze_map.plan_drag(img, state, TIREL.tiles, TIREL.pins, points, room)
                        self.assertLessEqual((abs(dx), abs(dy)), maze_map.DRAG_MOST)
                        self.assertTrue(any(maze_map.free(img, a + dx, b + dy, room) for a, b in points))
                        pic = maze_map._Picture(img)
                        for a in (-20, 0, 20):
                            self.assertIn(maze_map._tile(pic, x + a, y)[0], (maze_map.GROUND, maze_map.UNREAD, 'grey'))
                            self.assertFalse(pic.blue[y, x + a] or pic.orange[y, x + a])

    def test_pins_under_a_button_or_outside_are_not_tapped(self):
        img = picture(NATIVE, 'map_junction_nw_tirel_1280x720.png')
        state = self.maps.read(img, TIREL)
        free = {pin for pin in TIREL.pins if maze_map.free(img, *maze_map.pin_at(state, pin), explore_bot.PIN_ROOM)}
        self.assertEqual(free, {(-1, 1), (3, -9)}, 'the N button covers one, one is above the view')
        self.assertEqual({pin for pin in free if self.maps.white(img, maze_map.pin_at(state, pin))}, {(-1, 1)})
        x, y = maze_map.pin_at(state, (-1, 1))
        self.assertFalse(self.maps.white(img, (x + 12, y)))

    def test_a_pin_is_recognised_where_a_drag_brings_it(self):
        """Near the top edge half of it would be cut off."""
        h, w = self.maps.pin.shape[:2]
        for team in sorted(t for t in TIREL.tiles if len(TIREL.ways(t)) != 2 or t in TIREL.pins):
            state = maze_map.MapState(team, origin=tuple(c - k * maze_map.STEP for c, k in zip(maze_map.CENTRE, team)))
            for pin in TIREL.pins:
                img = np.zeros((540, 960, 3), np.uint8)
                x, y = maze_map.pin_at(state, pin)
                if not maze_map.free(img, x, y, explore_bot.PIN_ROOM):
                    _, (dx, dy) = maze_map.plan_drag(img, state, TIREL.tiles, TIREL.pins, [(x, y)], explore_bot.PIN_ROOM)
                    x, y = x + dx, y + dy
                    if not maze_map.free(img, x, y, explore_bot.PIN_ROOM):
                        continue                            # one drag is not enough
                left, top = int(round(x - w / 2)), int(round(y - h / 2))
                img[top:top + h, left:left + w] = self.maps.pin
                self.assertTrue(self.maps.white(img, (x, y)), (team, pin, x, y))

    def test_a_map_opened_in_the_far_north_west(self):
        """The game centres the team there too, even though the map hardly goes on."""
        state = self.maps.read(picture('live_20270101', 'map_tirel_area1_north_west_1042x586.png'), TIREL)
        self.assertEqual(state.pos, (-10, -14))
        self.assertEqual(state.fresh, set())

    def test_explore_rate_from_what_ocr_reads(self):
        vision, img = laby.Vision(), np.zeros((540, 960, 3), np.uint8)
        for text, rate in (('Explore Rate 100%', 100), ('Explore Rate 10096', 100), ('Explore Rate 4396', 43),
                           ('Explore Rate 96%', 96), ('Explore Rate 9696', 96), ('Explore Rate 96', None),
                           ('Explore Rate 7', None), ('Explore Rate 430%', None), ('', None), (None, None)):
            with self.subTest(text=text), patch.object(laby, '_read_labyrinth_title', return_value=text):
                self.assertEqual(vision.explore_rate(img), rate)

    def test_a_whole_pin_at_the_edge_of_the_map_can_be_tapped(self):
        """The map goes no further: the pin stays closer to the hint line than a drag would bring it."""
        img = picture('live_20270101', 'map_tirel_area1_north_edge_1044x587.png')
        at = maze_map.pin_at(self.maps.read(img, TIREL, opened=False), (-6, -18))
        self.assertFalse(maze_map.free(img, *at, explore_bot.PIN_ROOM))
        self.assertTrue(maze_map.free(img, *at, explore_bot.PIN_TAP_ROOM) and self.maps.white(img, at))

    def test_a_dragged_map_is_read_at_its_new_place(self):
        img = picture(NATIVE, 'map_tirel_area1_waypoints_1280x720.png')
        before = self.maps.read(img, TIREL)
        for dx, dy in ((0, 60), (-60, 40), (40, 100)):
            with self.subTest(drag=(dx, dy)):
                moved = np.zeros_like(img)
                h, w = img.shape[:2]
                moved[max(0, dy):, max(0, dx):w + min(0, dx)] = img[:h - max(0, dy), max(0, -dx):w - max(0, dx)]
                after = self.maps.read(moved, TIREL, opened=False)
                self.assertIsNone(after.pos)
                self.assertLess(np.abs(np.subtract(after.origin, before.origin) - (dx, dy)).max(), 1.5)
                both = maze_map.joined(before, after)
                self.assertEqual((both.pos, both.origin, both.fresh), (before.pos, after.origin, set()))
                self.assertEqual(both.walked, before.walked | after.walked)

    def test_only_what_two_pictures_show_counts(self):
        def state(walked=(), fresh=(), unread=(), pos=(0, 0), origin=(10.0, 10.0), doors=None):
            return maze_map.MapState(pos, set(walked), set(fresh), set(unread), doors=doors or {}, origin=origin)
        a = state([(0, 0), (1, 1)], [(2, 2)], [(3, 3)], doors={TIREL_LOCK: 'open', TIREL_BOSS_DOOR: 'open'})
        both = maze_map.agree(a, state([(0, 0)], [(2, 2), (3, 3), (1, 1)], origin=(11.0, 10.0),
                                       doors={TIREL_LOCK: 'open', TIREL_BOSS_DOOR: 'locked'}))
        self.assertEqual((both.walked, both.fresh, both.unread), ({(0, 0)}, {(2, 2)}, {(1, 1), (3, 3)}))
        self.assertEqual(both.doors, {TIREL_LOCK: 'open'})
        self.assertIsNone(maze_map.agree(None, a))
        self.assertIsNone(maze_map.agree(a, state([(0, 0)], origin=(13.0, 10.0))), 'the map still moves')
        self.assertIsNone(maze_map.agree(a, state([(0, 0)], pos=None)))
        many = [(k, k) for k in range(5)]
        self.assertIsNone(maze_map.agree(state(many), state(fresh=many)), 'the map still fades in')


if __name__ == '__main__':
    sys.exit(unittest.main())
