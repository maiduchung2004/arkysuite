"""Reads the big map of the Labyrinth against the master map of the Area (atlas.py): where the team stands, which tiles are
walked, which doors are open. Only pictures in, no game. Coordinates are on the 960x540 base frame (shared/base_layout.py).

The map is a lattice of squares turned by 45 degrees with the same step in every Labyrinth. A map that was just opened has
the team in the middle of its view (CENTRE); after a drag the lattice is found from the picture.
A covered tile is reported as unread, never as not walked. A reading that does not fit the master map gives None."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

import cv2
import numpy as np

from atlas import STEPS, step
from base_frame import BASE_H
from base_layout import layout

STEP = 21.22                            # px between neighbouring lattice columns and rows = half a tile diagonal
CENTRE = (341.0, 268.5)                 # the team on a map just opened, centre anchor group
PANEL_X = 678                           # the Area panel covers the map from here, right anchor group
PIN_DX, PIN_DY = 0.7, -29.7             # middle of a waypoint pin, seen from the middle of its tile
PIN_MATCH = 0.6
PIN_WHITE = 0.65                        # share of the template's brightness: 0.94 and more when reached, 0.47 and less when not
PIN_HEAD = 21                           # radius: the head covers the tiles above its own
# What lies over the map, left anchor group: Morale, the hint line, Explore Rate.
COVERS = ((16, 12, 90, 60), (84, 14, 316, 46), (12, 488, 168, 528))
BUTTONS = ((97, 144, 'L'), (97, 415, 'L'), (583, 144, 'R'), (583, 415, 'R'))
BUTTON_REACH = 50
WALKED, FRESH, GROUND, UNREAD = 'walked', 'fresh', 'ground', 'unread'
GREY_EDGE = 17                          # a grey tile is at least this much brighter than the ground right beside it
HOLE = 2                                # so few corridor tiles read as ground are covered or faint, not gone
MIN_TILES = 16                          # corridor tiles needed to recognise a place
MAX_BAD = 0.08                          # share of read tiles that may disagree with the master map
MIN_LEAD = 0.25                         # the best place must beat the next one by this share of its score
OFF_CENTRE = 6.0                        # px the lattice of a map just opened may be off CENTRE
STILL = 2.0                             # px between two pictures of a map that stands still
FLICKER = 2                             # tiles two such pictures may show differently
BUTTON_ROOM = 42                        # px from the middle of a direction button where a tap is safe
TILE_ROOM = 12                          # px around the middle of a tile that must be in sight to read it
DRAG_MOST, DRAG_LEAST, DRAG_GRID = (260, 200), 40, 20
KEEP_TILES = 20                         # corridor tiles that stay in sight, or the place is not recognised after the drag
GRIP_EDGE = 30                          # px a drag keeps from the edges, at both ends
GRIP_ROOM = 40                          # a drag starts this far from corridors and pins: a press on a pin opens its popup

_R = int(round(STEP))
_yy, _xx = np.mgrid[-_R:_R + 1, -_R:_R + 1]
_INNER = np.abs(_xx) + np.abs(_yy) <= 15
_DIAMOND = (np.abs(_xx) + np.abs(_yy) <= STEP).astype(np.float32)
_DIAMOND /= _DIAMOND.sum()


@dataclass
class MapState:
    """Tiles and doors in the coordinates of the master map. Tiles outside the view are in none of the sets."""
    pos: tuple | None                   # None: the map was dragged, or the team is between two tiles
    walked: set = field(default_factory=set)
    fresh: set = field(default_factory=set)
    unread: set = field(default_factory=set)
    missing: set = field(default_factory=set)       # the master map has a corridor here, the game shows ground
    extra: set = field(default_factory=set)         # a corridor beside a known one that the master map lacks, or light
    reached: set = field(default_factory=set)       # waypoints with a white pin
    doors: dict = field(default_factory=dict)       # door -> 'open' | 'locked'; a door not recognised is left out
    origin: tuple = (0.0, 0.0)          # px of tile (0, 0) of the master map in this picture

    def px(self, tile):
        return self.origin[0] + tile[0] * STEP, self.origin[1] + tile[1] * STEP


def colours(img):
    """(blue = walked, orange = waypoint room) masks."""
    m = img.astype(np.int16)
    b, g, r = m[..., 0], m[..., 1], m[..., 2]
    return (b > 100) & (b - r > 45) & (b - g > 25), (r > 80) & (r - b > 50) & (r - g > 25) & (b < 75)


class _Picture:
    """Masks of one map picture, cut to the part where the map is readable."""

    def __init__(self, img):
        left, _, right = layout(img)
        self.x0, self.x1 = left, PANEL_X + right
        self.h = img.shape[0]
        part = img[:, :self.x1]
        self.m = m = part.astype(np.int16)
        self.low, self.high = m.min(axis=2), m.max(axis=2)
        self.blue, self.orange = colours(part)
        self.soft = cv2.blur(self.low.astype(np.float32), (3, 3))
        # Icons and the glow around the team cover a tile without telling what is below.
        yellow = (m[..., 1] - m[..., 0] > 25) & (m[..., 2] - m[..., 0] > 20) & (self.high > 90)
        self.bright = (((self.high > 150) | ((self.high > 105) & (self.high - self.low > 75)) | yellow)
                       & ~self.blue & ~self.orange)
        self.hidden = np.zeros(self.low.shape, bool)
        self.hidden[:, :left] = True
        self.covers = [(x0 + left, y0, x1 + left, y1) for x0, y0, x1, y1 in COVERS]
        for x0, y0, x1, y1 in self.covers:
            self.hidden[y0:y1, x0:x1] = True
        gold = (m[..., 2] - m[..., 0] > 40) & ~self.orange
        for x, y, side in BUTTONS:
            x += left if side == 'L' else right
            near = slice(y - BUTTON_REACH, y + BUTTON_REACH), slice(x - BUTTON_REACH, x + BUTTON_REACH)
            self.hidden[near] |= gold[near]

    def hide(self, x, y, radius):
        x, y = int(round(x)), int(round(y))
        y0, x0 = max(0, y - radius), max(0, x - radius)
        part = self.hidden[y0:max(0, y + radius + 1), x0:max(0, x + radius + 1)]
        yy, xx = np.ogrid[y0:y0 + part.shape[0], x0:x0 + part.shape[1]]
        part |= np.hypot(yy - y, xx - x) <= radius


def lattice(pic):
    """px of one lattice point, from the corridors in the picture, or None with too few of them."""
    low = pic.low.astype(np.float32)
    grey = ((pic.low >= 44) & (pic.high - pic.low <= 30) & (pic.high < 150) & (low - cv2.blur(low, (91, 91)) > 8))
    grey = cv2.morphologyEx(grey.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)) > 0
    m = (pic.blue | pic.orange | grey).astype(np.float32)
    for x0, y0, x1, y1 in pic.covers:
        m[y0:y1, x0:x1] = 0
    if m.sum() < 3 * 900:
        return None
    fill = cv2.filter2D(m, -1, _DIAMOND, borderType=cv2.BORDER_CONSTANT) ** 2
    h, w = fill.shape

    def score(px, py):
        total = 0.0
        for j in range(-1, int(h / STEP) + 1):
            y = int(round(py + j * STEP))
            if 0 <= y < h:
                xs = np.round(px + STEP * (np.arange(-2, int(w / STEP) + 2, 2) + j % 2)).astype(int)
                total += float(fill[y, xs[(xs >= 0) & (xs < w)]].sum())
        return total

    _, px, py = max((score(px, py), px, py) for py in np.arange(0, STEP, 2.0) for px in np.arange(0, 2 * STEP, 2.0))
    _, px, py = max((score(px + a, py + b), px + a, py + b)
                    for a in np.arange(-2, 2.1, 0.5) for b in np.arange(-2, 2.1, 0.5))
    return float(px), float(py)


def _near(origin, at):
    """(lattice tile nearest to the point `at`, distance in px)."""
    i, j = (at[0] - origin[0]) / STEP, (at[1] - origin[1]) / STEP
    spots = [(a, b) for a in (int(np.floor(i)), int(np.floor(i)) + 1) for b in (int(np.floor(j)), int(np.floor(j)) + 1)
             if (a + b) % 2 == 0]
    best = min(spots, key=lambda t: np.hypot(i - t[0], j - t[1]))
    return best, float(np.hypot(i - best[0], j - best[1]) * STEP)


def _tile(pic, x, y):
    """(kind, edges): WALKED, FRESH, GROUND, UNREAD, or 'grey' = perhaps a fresh tile, with the sharpness of its edges."""
    y0, y1, x0, x1 = max(0, y - _R), min(pic.h, y + _R + 1), max(0, x - _R), min(pic.x1, x + _R + 1)
    inner = _INNER[y0 - y + _R:y1 - y + _R, x0 - x + _R:x1 - x + _R]
    at = slice(y0, y1), slice(x0, x1)
    use = inner & ~pic.hidden[at]
    if use.sum() < 0.5 * _INNER.sum():
        return UNREAD, {}
    seen = use & ~pic.bright[at]
    share = seen.sum() / use.sum()
    blue, orange = pic.blue[at], pic.orange[at]
    if blue[use].mean() > 0.45 or (share > 0.2 and blue[seen].mean() > 0.6):
        return WALKED, {}
    if orange[use].mean() > 0.45 or (share > 0.2 and orange[seen].mean() > 0.6):
        # The wooden sign with the name of the next Area is orange too, but far wider than a tile.
        for a, b in ((x - 44, x - 25), (x + 25, x + 44)):
            side = pic.orange[max(0, y - 6):y + 7, max(0, a):max(0, b)]
            if side.size > 60 and side.mean() > 0.35:
                return UNREAD, {}
        px = pic.m[at][seen & orange]
        if np.median(px[:, 1] / np.maximum(px[:, 2], 1)) > 0.65:        # golden light around the team
            return UNREAD, {}
        return (WALKED if np.median(px[:, 2]) > 150 else FRESH), {}
    if share < 0.25:
        return UNREAD, {}
    if np.median(pic.low[at][seen]) < 46:
        return GROUND, {}
    if np.median((pic.high - pic.low)[at][seen]) > 28:          # ground in bright colours shows through a fresh tile
        return UNREAD, {}
    # A fresh tile is an even white veil with a sharp edge; light from the scene fades out slowly.
    edges = {}
    for way, (dx, dy) in STEPS.items():
        steps = []
        for k in range(-9, 10, 2):
            ex, ey = x + dx * STEP / 2 + k * dx, y + dy * STEP / 2 - k * dy
            a = int(round(ey - 3 * dy)), int(round(ex - 3 * dx))
            c = int(round(ey + 3 * dy)), int(round(ex + 3 * dx))
            if all(0 <= p[0] < pic.h and 0 <= p[1] < pic.x1 and not pic.bright[p] and not pic.hidden[p] for p in (a, c)):
                steps.append(pic.soft[a] - pic.soft[c])
        if len(steps) >= 5:
            edges[way] = float(np.median(steps))
    return 'grey', edges


def _tiles(pic, origin):
    """Lattice tile -> kind for the whole view."""
    raw = {}
    i0, j0 = int(-origin[0] / STEP) - 2, int(-origin[1] / STEP) - 2
    for j in range(j0, j0 + int(pic.h / STEP) + 5):
        for i in range(i0, i0 + int(pic.x1 / STEP) + 5):
            x, y = int(round(origin[0] + i * STEP)), int(round(origin[1] + j * STEP))
            if (i + j) % 2 == 0 and pic.x0 + _R // 2 <= x < pic.x1 - _R // 2 and _R // 2 <= y < pic.h - _R // 2:
                raw[i, j] = _tile(pic, x, y)
    out = {}
    for t, (kind, edges) in raw.items():
        if kind == 'grey':
            sharp = blurred = joined = 0
            for way in STEPS:
                other = raw.get(step(t, way), (UNREAD,))[0]
                if other in (WALKED, FRESH, 'grey'):
                    joined += 1
                elif other == GROUND and way in edges:
                    sharp += edges[way] >= GREY_EDGE
                    blurred += edges[way] < GREY_EDGE
            kind = (FRESH if sharp > blurred or (sharp == blurred == 0 and joined >= 2)
                    else GROUND if blurred > sharp else UNREAD)
        out[t] = kind
    return out


def _groups(tiles):
    """Splits a set of tiles into connected parts."""
    left = set(tiles)
    while left:
        part, todo = set(), [left.pop()]
        while todo:
            t = todo.pop()
            part.add(t)
            near = {step(t, way) for way in STEPS} & left
            left -= near
            todo.extend(near)
        yield part


def _place(tiles, pins, atlas, team=None):
    """Shift from lattice tiles to the master map, or None: another Area, too little in view, or two places fit nearly as
    well. `team`: lattice tile of the team, which must lie on a corridor."""
    on = [t for t, kind in tiles.items() if kind in (WALKED, FRESH)]
    if len(on) < MIN_TILES:
        return None
    votes = Counter((b[0] - a[0], b[1] - a[1]) for a in on for b in atlas.tiles)
    fits = []
    for (x, y), both in votes.items():
        if both < 0.6 * len(on) or team is not None and (team[0] + x, team[1] + y) not in atlas.tiles:
            continue
        bad = sum(((i + x, j + y) in atlas.tiles) != (kind != GROUND) for (i, j), kind in tiles.items() if kind != UNREAD)
        right = sum((i + x, j + y) in atlas.pins for i, j in pins)
        fits.append((both - 2 * bad + 3 * right - 3 * (len(pins) - right), (x, y), bad))
    fits.sort(reverse=True)
    if not fits or fits[0][0] <= 0 or fits[0][2] > MAX_BAD * sum(kind != UNREAD for kind in tiles.values()):
        return None
    if len(fits) > 1 and fits[0][0] - fits[1][0] < MIN_LEAD * fits[0][0]:
        return None
    return fits[0][1]


def _door(pic, x, y, way):
    """A locked door is a red bar with a padlock across the edge, an open one a dashed green line."""
    if any(x0 - 12 < x < x1 + 12 and y0 - 12 < y < y1 + 12 for x0, y0, x1, y1 in pic.covers):
        return None                                 # the Morale box turns red when Morale is low
    dx, dy = STEPS[way]
    red = green = 0
    for k in range(-10, 11):
        px, py = int(round(x + k * dx)), int(round(y - k * dy))
        if not (pic.x0 < px < pic.x1 - 1 and 1 <= py < pic.h - 1):
            return None
        m = pic.m[py - 1:py + 2, px - 1:px + 2]
        b, g, r = m[..., 0], m[..., 1], m[..., 2]
        red += bool(((r > 120) & (r - g > 80) & (np.abs(g - b) < 30)).any())
        green += bool(((g > 110) & (g - r > 25) & (g - b > 45)).any())
    return 'locked' if red >= 5 else 'open' if green >= 9 else None


def agree(a, b):
    """What two pictures of the map in a row both show, or None when it still moved or changed."""
    if a is None or b is None or a.pos != b.pos or np.hypot(*np.subtract(a.origin, b.origin)) > STILL:
        return None
    both = MapState(b.pos, origin=b.origin, extra=a.extra & b.extra, reached=a.reached & b.reached,
                    doors={door: now for door, now in a.doors.items() if b.doors.get(door) == now})
    seen = [s.walked | s.fresh | s.missing for s in (a, b)]
    for kind in ('walked', 'fresh', 'missing'):
        setattr(both, kind, getattr(a, kind) & getattr(b, kind))
    sure = both.walked | both.fresh | both.missing
    if len((seen[0] & seen[1]) - sure) > FLICKER:
        return None
    both.unread = (seen[0] | seen[1] | a.unread | b.unread) - sure
    return both


def joined(a, b):
    """`a` with what `b`, read later while the same map was open, shows besides. The origin is that of `b`."""
    known = a.walked | a.fresh | a.missing
    out = MapState(a.pos, origin=b.origin, extra=a.extra | b.extra, reached=a.reached | b.reached, doors={**b.doors, **a.doors})
    for kind in ('walked', 'fresh', 'missing'):
        setattr(out, kind, getattr(a, kind) | getattr(b, kind) - known)
    out.unread = (a.unread | b.unread) - out.walked - out.fresh - out.missing
    return out


def free(img, x, y, room):
    """Nothing of the game lies over this point of the map, and the map goes on for `room` px around it."""
    left, _, right = layout(img)
    if not (left + room <= x <= PANEL_X + right - room and room <= y <= BASE_H - room):
        return False
    if any(x0 + left - room < x < x1 + left + room and y0 - room < y < y1 + room for x0, y0, x1, y1 in COVERS):
        return False
    return all(max(abs(x - bx - (left if side == 'L' else right)), abs(y - by)) > BUTTON_ROOM for bx, by, side in BUTTONS)


def pin_at(state, pin):
    x, y = state.px(pin)
    return x + PIN_DX, y + PIN_DY


def in_sight(img, state, tiles):
    return {t for t in tiles if free(img, *state.px(t), TILE_ROOM)}


def directions(dx, dy):
    """{(axis, sign)} of a drag."""
    return {(axis, 1 if d > 0 else -1) for axis, d in enumerate((dx, dy)) if d}


def plan_drag(img, state, tiles, pins, points, room=TILE_ROOM, edges=frozenset()):
    """((x, y), (dx, dy)): where to take hold of the map and how far to pull it so that most of `points` come in sight, the
    shortest way; when none can, towards the nearest one. None: no way, or no empty spot to hold.
    `edges`: directions() in which the map goes no further."""
    _, mid, _ = layout(img)
    corridors = [state.px(t) for t in tiles]
    rated = []
    for dx in range(-DRAG_MOST[0], DRAG_MOST[0] + 1, DRAG_GRID):
        for dy in range(-DRAG_MOST[1], DRAG_MOST[1] + 1, DRAG_GRID):
            far = float(np.hypot(dx, dy))
            if far < DRAG_LEAST or directions(dx, dy) & edges:
                continue
            shown = sum(free(img, x + dx, y + dy, room) for x, y in points)
            away = min(np.hypot(x + dx - CENTRE[0] - mid, y + dy - CENTRE[1]) for x, y in points)
            rated.append((-shown, far if shown else float(away), dx, dy))
    for _, _, dx, dy in sorted(rated):
        if sum(free(img, x + dx, y + dy, TILE_ROOM) for x, y in corridors) >= KEEP_TILES:
            hold = _grip(img, corridors + [pin_at(state, pin) for pin in pins], dx, dy)
            if hold:
                return hold, (dx, dy)
    return None


def _grip(img, things, dx, dy):
    _, _, right = layout(img)
    at = np.array(things, np.float32)
    spots = []
    for x in range(DRAG_GRID, PANEL_X + right, DRAG_GRID):
        for y in range(DRAG_GRID, BASE_H, DRAG_GRID):
            if free(img, x, y, GRIP_EDGE) and free(img, x + dx, y + dy, GRIP_EDGE):
                spots.append((float(np.hypot(at[:, 0] - x, at[:, 1] - y).min()), x, y))
    best = max(spots, default=(0.0, 0, 0))
    return best[1:] if best[0] >= GRIP_ROOM else None


class MazeMap:
    def __init__(self, pin):
        self.pin = pin                  # assets/map_pin.png, a reached waypoint

    def _pin_in_view(self, at):
        return at[1] + PIN_DY - self.pin.shape[0] / 2 > 3

    def _pin(self, img, x, y):
        """True = a white pin stands on this tile, False = a grey one, None = no pin seen."""
        h, w = self.pin.shape[:2]
        x0, y0 = int(round(x + PIN_DX - w / 2)) - 3, int(round(y + PIN_DY - h / 2)) - 3
        part = img[max(0, y0):max(0, y0 + h + 6), max(0, x0):max(0, x0 + w + 6)]
        if part.shape[0] < h or part.shape[1] < w:
            return None
        _, score, _, (px, py) = cv2.minMaxLoc(cv2.matchTemplate(part, self.pin, cv2.TM_CCOEFF_NORMED))
        if score < PIN_MATCH:
            return None
        return bool(part[py:py + h, px:px + w].mean() >= PIN_WHITE * self.pin.mean())

    def white(self, img, at):
        """The pin of an entered waypoint is at this point of the live picture."""
        return self._pin(img, at[0] - PIN_DX, at[1] - PIN_DY) is True

    def read(self, img, atlas, opened=True):
        """`opened`: the map was opened just now and not dragged, so the team is in the middle. Without it, and when the team
        is walking, the state has no `pos`. -> MapState or None."""
        pic = _Picture(img)
        origin = lattice(pic)
        if origin is None:
            return None
        team, off = _near(origin, (CENTRE[0] + layout(img)[1], CENTRE[1]))
        stands = opened and off <= OFF_CENTRE
        tiles = _tiles(pic, origin)
        pins = {t: self._pin(img, origin[0] + t[0] * STEP, origin[1] + t[1] * STEP)
                for t, kind in tiles.items() if kind != GROUND}
        shift = _place(tiles, [t for t, white in pins.items() if white is not None], atlas, team if stands else None)
        if shift is None:
            return None
        x, y = shift
        state = MapState((team[0] + x, team[1] + y) if stands else None,
                         origin=(origin[0] - x * STEP, origin[1] - y * STEP))
        state.reached = {(i + x, j + y) for (i, j), white in pins.items() if white} & atlas.pins
        for t in atlas.pins:
            px, py = state.px(t)
            pic.hide(px + PIN_DX, py + PIN_DY, PIN_HEAD)
        kinds = {(i + x, j + y): kind for (i, j), kind in _tiles(pic, origin).items()}
        for (i, j), white in pins.items():
            t = i + x, j + y
            # The shade of orange is not enough: a picture of the map still fading in crosses it both ways.
            if t in atlas.pins and (kinds[t] != FRESH if white is False else not white and self._pin_in_view(state.px(t))):
                kinds[t] = UNREAD
        kinds.update(dict.fromkeys(state.reached | ({state.pos} if stands else set()), WALKED))
        for t in atlas.tiles & set(kinds):
            {WALKED: state.walked, FRESH: state.fresh, GROUND: state.missing, UNREAD: state.unread}[kinds[t]].add(t)
        for part in list(_groups(state.missing)):
            if len(part) <= HOLE:
                state.missing -= part
                state.unread |= part
        odd = {t for t, kind in kinds.items() if kind in (WALKED, FRESH)} - atlas.tiles
        for part in _groups(odd):
            if any(step(t, way) in atlas.tiles for t in part for way in STEPS):
                state.extra |= part
        for t, way in atlas.doors:
            px, py = state.px(t)
            shown = _door(pic, px + STEPS[way][0] * STEP / 2, py + STEPS[way][1] * STEP / 2, way)
            if shown:
                state.doors[t, way] = shown
        return state
