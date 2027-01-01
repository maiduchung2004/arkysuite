"""Master maps of Labyrinth Areas: what never changes (corridors, waypoints, Warp Gate pairs, doors). Walked tiles and open
doors are read from the game (maze_map.py). Pure data and logic: no game, no image.
A tile is (i, j) on the lattice of the big map, turned by 45 degrees: N (-1, -1), E (1, -1), W (-1, 1), S (1, 1).
(0, 0) is where the team stands after entering. Two tiles one step apart are always connected, a door may close the edge."""
from __future__ import annotations

from dataclasses import dataclass

STEPS = {'N': (-1, -1), 'E': (1, -1), 'W': (-1, 1), 'S': (1, 1)}


def step(tile, way):
    dx, dy = STEPS[way]
    return tile[0] + dx, tile[1] + dy


def _leg(start, end):
    """All tiles of a straight corridor, both ends included."""
    (x, y), (x1, y1) = start, end
    if abs(x1 - x) != abs(y1 - y) or x == x1:
        raise ValueError(f'not a straight corridor: {start} {end}')
    dx, dy = (1 if x1 > x else -1), (1 if y1 > y else -1)
    return {(x + k * dx, y + k * dy) for k in range(abs(x1 - x) + 1)}


@dataclass(frozen=True)
class Atlas:
    title: str                  # Area name as the game writes it
    legs: tuple
    pins: frozenset             # tiles with a waypoint (Clear Portal)
    doors: dict                 # (tile, 'E' or 'S') -> tile of the object that opens it, None = not an object
    pairs: tuple = ()           # Warp Gates: (gate, gate)
    merchants: frozenset = frozenset()      # the team also stops there, in the middle of a corridor
    statues: frozenset = frozenset()        # open their doors when the team walks over them, without a tap
    entry: tuple = (0, 0)

    def __post_init__(self):
        object.__setattr__(self, 'tiles', frozenset().union(*(_leg(a, b) for a, b in self.legs)))
        object.__setattr__(self, 'keys', frozenset(self.doors.values()) - {None} - self.statues)   # need a tap
        self._check()

    def _check(self):
        """A mistake in the data must fail here, not in the maze."""
        gates = [g for pair in self.pairs for g in pair]
        if not ({self.entry, *gates} | self.pins | self.merchants | self.statues | self.keys) <= self.tiles:
            raise ValueError(f'{self.title}: something lies outside the corridors')
        if len({(i + j) % 2 for i, j in self.tiles}) != 1:
            raise ValueError(f'{self.title}: tiles off the lattice')
        if len(gates) != len(set(gates)):
            raise ValueError(f'{self.title}: a gate in two pairs')
        if not all(way in 'ES' and {tile, step(tile, way)} <= self.tiles for tile, way in self.doors):
            raise ValueError(f'{self.title}: a door without a corridor')
        if self._reachable() != self.tiles:
            raise ValueError(f'{self.title}: a part without a way in')

    def _reachable(self):
        link = {a: b for pair in self.pairs for a, b in (pair, pair[::-1])}
        seen, todo = {self.entry}, [self.entry]
        while todo:
            tile = todo.pop()
            for other in (*(step(tile, way) for way in STEPS), link.get(tile, tile)):
                if other in self.tiles and other not in seen:
                    seen.add(other)
                    todo.append(other)
        return seen

    def ways(self, tile):
        return frozenset(way for way in STEPS if step(tile, way) in self.tiles)


ATLASES = {
    # Walked from 43 % to 100 % in the game: every tile, waypoint and door seen.
    ('tirel', 1): Atlas(
        title='Hall of Silence',
        legs=(((-15, -11), (-5, -1)), ((-14, -10), (-6, -18)), ((-6, -18), (3, -9)), ((-6, 0), (3, -9)),
              ((-4, -8), (2, -2)), ((-2, -14), (-1, -15)), ((-1, 1), (2, -2))),
        pins=frozenset({(-1, 1), (3, -9), (-10, -6), (-6, -18)}),
        doors={((-1, -5), 'E'): (-4, -8), ((-11, -7), 'S'): None},
        merchants=frozenset({(-10, -14)}),
        statues=frozenset({(-4, -8)}),
    ),
    # Corridors and doors agree with own pictures. Gate pairs and the door list of each Barrier Stone come from a published
    # map (game8.jp 349691) and are not walked yet.
    ('nixied', 1): Atlas(
        title='Aurora Forest',
        legs=(((-39, -11), (-29, -21)), ((-38, -12), (-31, -5)), ((-31, -13), (-24, -6)), ((-31, -5), (-23, -13)),
              ((-30, -20), (-23, -13)), ((-25, -1), (-18, 6)), ((-25, 1), (-18, -6)), ((-18, -16), (0, 2)),
              ((-18, -6), (-5, 7)), ((-18, 6), (-12, 0)), ((-15, -21), (-7, -13)), ((-15, -21), (-3, -33)),
              ((-11, -29), (-4, -22)), ((-7, 7), (3, -3)), ((-4, -10), (0, -14)), ((-4, -10), (10, 4)),
              ((-3, -33), (6, -24)), ((0, -14), (14, 0)), ((5, -25), (6, -26)), ((7, -17), (12, -12)),
              ((7, -7), (13, -13)), ((10, 4), (14, 0))),
        pins=frozenset({(-39, -11), (-31, -5), (-29, -21), (-23, -13), (-18, -6), (-18, 6), (-17, -15), (-15, -21), (-12, 0),
                        (-10, -28), (-5, 7), (-3, -33), (-1, 1), (0, -14), (7, -7), (8, -16), (14, 0)}),
        doors={**dict.fromkeys((((-8, -14), 'S'), ((-10, -28), 'S'), ((-9, -27), 'E'), ((-2, 0), 'S')), (-8, -14)),
               **dict.fromkeys((((5, -25), 'S'), ((-1, 1), 'S')), (4, -26)),
               **dict.fromkeys((((-7, 7), 'E'), ((-13, -11), 'S'), ((-30, -12), 'S'), ((-28, -10), 'S')), (-30, -20)),
               **dict.fromkeys((((-31, -13), 'S'), ((-29, -11), 'S'), ((-6, -4), 'S')), (-38, -12))},
        pairs=(((-4, -22), (7, -17)), ((-7, -13), (-11, -29)), ((6, -24), (0, 2)), ((-25, -1), (-24, -6)),
               ((-7, 7), (-28, -10))),
        merchants=frozenset({(-12, -10)}),
    ),
}
