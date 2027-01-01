"""Decisions of the 100 % mode: where to go next on the master map of an Area. Pure logic: no game, no image.

The corridors come from the Atlas; walked tiles, entered waypoints and open doors are read from the big map (`see_map`) and
kept for the run. The caller also reports what happened after each action. `decide()` returns one action, one leg at most:
    ('look', why)             open the big map, read it, call see_map(); why = 'position' or 'all' (the whole map)
    ('go', way, goal)         tap a direction button
    ('teleport', pin, goal)   to an entered waypoint
    ('gate', gate, goal)      use the Warp Gate the team stands on
    ('key', tile)             tap the Barrier Stone the team stands on
    ('end', code, info)       'done' (the game shows 100 %), 'partly', 'changed' (the maze is not the one of the Atlas) or
                              'lost' (the team was not found on the map LOST_LIMIT times in a row)
The game beats the Atlas: direction buttons and the picture of the map correct it for the rest of the run."""
from __future__ import annotations

from collections import Counter
import heapq

from atlas import STEPS, step

OPPOSITE = {'N': 'S', 'S': 'N', 'E': 'W', 'W': 'E'}
WALK, TELEPORT, GATE = 1.0, 3.0, 1.0    # Morale
FRESH = 2.0                             # expected battle cost of a tile not walked in this entry
TAPS = 3                                # tries of one stone, gate or waypoint before it counts as not answering
LOST_LIMIT = 4
FLIPS = 3                               # openings believed per door: a reading that flickers must not go on for ever
GOAL_TRIES = 3                          # legs towards one goal that did not bring the team nearer
MAX_DIFF = 3                            # corridor tiles that may differ from the Atlas before the maze counts as changed
STALE_ENTRIES = 3                       # lost entries in a row without anything new


def edge(tile, way):
    return (tile, way) if way in 'ES' else (step(tile, way), OPPOSITE[way])


class Explorer:
    def __init__(self, atlas):
        self.atlas = atlas
        self.tiles = set(atlas.tiles)
        self.pins, self.keys, self.gates = set(atlas.pins), set(atlas.keys), {g for pair in atlas.pairs for g in pair}
        self.links = {a: b for pair in atlas.pairs for a, b in (pair, pair[::-1])}
        self.walked_ever = set()        # blue or orange on the big map, or walked by this run
        self.walked_now = set()         # in this entry: no monster left there
        self.walked_run = set()         # in this run, over all entries
        self.dropped = set()            # tiles of the Atlas the direction buttons deny
        self.doors = {}                 # door -> 'locked' | 'open'
        self.pos = None                 # None: the big map must be read
        self.leg = None                 # (start, way) of a walk whose end is not known yet
        self.ways_now = None            # direction buttons of this stop
        self.used, self.silent = set(), set()                   # stones that answered / did not answer TAPS taps
        self.dead_gates, self.dead_pins = set(), set()
        self.failed = Counter()         # ('key' | 'gate' | 'pin', tile) -> failed tries
        self.opened = Counter()
        self.epoch = 0                  # goes up when a stone was used or a door opened
        self.blocked = {}               # edge -> epoch in which it did not let the team through
        self.reopened = set()           # blocked edges without a door, tried once more before the end
        self.passed = set()             # doors the team went through: open, whatever the map seems to show
        self.knocked = {}               # locked door -> (stones used, doors opened) when it was last walked against
        self.lost = 0
        self.rate = None                # Explore Rate shown by the game
        self.best_rate = 0              # tells of tiles that were walked but not in sight since
        self.nearest, self.fails = {}, Counter()                # (goal, progress) -> lowest cost seen / legs without gain
        self.legs, self.asked = 0, {}   # walks and teleports started; (goal, progress) -> how many at the last decision
        self.given_up = {}              # goal -> progress() when it was dropped
        self.checked = None             # progress() at the last look before giving up
        self.doubted = False
        self.diff = set()               # tiles where the game differs from the Atlas
        self.odd = Counter()            # corridor tile on the big map that the Atlas lacks -> looks
        self.tested = set()             # odd tiles tried once at the end
        self.read_now = set()
        self.entry_kept = self.kept()
        self.stale = 0
        self.unsure = False             # the last entry may have walked tiles that nobody saw

    # what the game shows
    def see_map(self, state, rate=None):
        """One sure reading (maze_map.MapState with `pos`). Tiles that were not read keep what is known of them."""
        read, first = state.walked | state.fresh, not self.walked_run
        self.odd.update(state.extra - self.tiles - self.tested)
        self.read_now = read
        self.lost = 0
        self.walked_ever = (self.walked_ever - state.fresh) | state.walked & (self.tiles | {state.pos})
        opened = {door for door, now in state.doors.items() if now == 'open' and self.opened[door] < FLIPS
                  and (self.doors.get(door, 'open') != 'open' or self.blocked.get(door) == self.epoch)}
        self.opened.update(opened)
        self.doors.update({door: 'open' if door in self.passed else now for door, now in state.doors.items()})
        if opened:
            self.epoch += 1
        self.see_rate(rate)
        if self.leg:
            self._learn_leg(*self.leg, state)
        self.leg = None
        self._stand(state.pos)
        if self.ways_now:
            self._trust_buttons(self.ways_now)
        if first:                       # walked before this run: nothing new
            self.entry_kept = self.kept()

    def see_rate(self, rate):
        if rate is not None:
            self.rate, self.best_rate = rate, max(rate, self.best_rate)

    def _learn_leg(self, start, way, state):
        """The team stops at every branch, so a tile it passed has none."""
        line = [start]
        while line[-1] != state.pos and len(line) < 40:
            line.append(step(line[-1], way))
        if line[-1] != state.pos:
            return
        for tile in line[1:-1]:
            if tile in state.fresh:
                continue
            self._stand(tile)
            for side in STEPS:
                if side not in (way, OPPOSITE[way]) and step(tile, side) not in self.read_now:
                    self._drop(step(tile, side))

    def not_placed(self):
        """The big map was open but the team was not found on it."""
        self.lost += 1

    def lose_place(self, ways=None):
        self.pos, self.ways_now = None, None if ways is None else set(ways)

    def _differs(self, tile):
        if tile not in self.tested:
            self.diff.add(tile)

    def _drop(self, tile):
        if tile in self.tiles and tile not in self.walked_ever:
            self._differs(tile)
            self.tiles.discard(tile)
            self.dropped.add(tile)

    def _trust_buttons(self, ways):
        """A locked door keeps its button, so buttons and corridors must be the same set."""
        for way in STEPS:
            tile = step(self.pos, way)
            if way not in ways:
                self._drop(tile)
            elif tile not in self.tiles:
                self._differs(tile)
                self.tiles.add(tile)
                self.dropped.discard(tile)

    def _stand(self, tile):
        if tile not in self.tiles:
            self._differs(tile)
        self.pos = tile
        for known in (self.tiles, self.walked_ever, self.walked_now, self.walked_run):
            known.add(tile)

    def new_entry(self):
        """Entered the same Area again: tiles, doors and waypoints stay, monsters are back."""
        self.pos = self.leg = self.ways_now = None
        for forgotten in (self.walked_now, self.blocked, self.given_up, self.dead_gates, self.dead_pins, self.silent,
                          self.failed):
            forgotten.clear()
        self.epoch += 1
        self.entry_kept = self.kept()

    def set_out(self, way):
        """The team left this stop."""
        self.leg, door = (self.pos, way), edge(self.pos, way)
        self.legs += 1
        if self.doors.get(door) == 'locked':
            self.passed.add(door)
            self.doors[door] = 'open'

    def arrived(self, ways, certain=True, spent=None):
        """The direction buttons after a walk. A tile is accepted only when exactly one tile of the corridor fits and nothing
        else (a story scene, a lost connection) could have moved the team; otherwise the next decision is a look.
        `spent`: Morale paid on a walk without a battle = tiles walked."""
        self.ways_now = set(ways)
        start, way = self.leg
        line, tile = [], start
        while step(tile, way) in self.tiles and not self.shut(tile, way):
            tile = step(tile, way)
            line.append(tile)
        fits = [k for k, t in enumerate(line) if self.ways(t) == self.ways_now]
        # The first tile that is not a plain corridor always stops the team.
        first = next((k for k, t in enumerate(line) if self.ways(t) != {way, OPPOSITE[way]} or t in self.stops()), len(line))
        fits = [k for k in fits if k <= first]
        if spent is not None:
            fits = [k for k in fits if k + 1 == spent]
        elif step(tile, way) in self.tiles:     # a battle may have opened the door at the end of the line
            fits = []
        if not certain or self.diff or self.tested or len(fits) != 1:
            self.pos = None                     # the leg stays: see_map() learns from it
            return False
        for tile in line[:fits[0] + 1]:
            self._stand(tile)
        self.leg = None
        return True

    def landed(self, pin, ways):
        """After a teleport. False: the buttons are not those of the waypoint."""
        self.leg, self.ways_now = None, set(ways)
        self.legs += 1
        if self.ways(pin) != self.ways_now:
            self.pos = None
            return False
        self._stand(pin)
        return True

    def stops(self):
        return self.keys | self.gates | self.pins | self.atlas.merchants

    def no_move(self, way):
        """TAPS taps and the team did not move: shut until a stone or a door changes."""
        self.blocked[edge(self.pos, way)] = self.epoch
        self.leg = None

    def key_result(self, key, answered):
        if answered:
            self.used.add(key)
            self.epoch += 1
        else:
            self._failed('key', key, self.silent)
        self.pos = None                         # look which doors changed

    def gate_result(self, gate, landed):
        """A pair of the Atlas that did not answer is tried again; one that leads elsewhere is replaced."""
        if landed is None or landed == gate:
            self._failed('gate', gate, self.dead_gates)
        elif self.links.get(gate) != landed:
            for a in [a for a, b in self.links.items() if {a, b} & {gate, landed}]:
                del self.links[a]
            self.links[gate], self.links[landed] = landed, gate

    def teleport_failed(self, pin):
        self._failed('pin', pin, self.dead_pins)

    def _failed(self, kind, tile, dead):
        self.failed[kind, tile] += 1
        if self.failed[kind, tile] >= TAPS:
            dead.add(tile)

    # the maze as a graph
    def ways(self, tile):
        return {way for way in STEPS if step(tile, way) in self.tiles}

    def shut(self, tile, way):
        door = edge(tile, way)
        return self.doors.get(door) == 'locked' or self.blocked.get(door) == self.epoch

    def closed(self):
        """Anything shut: read as locked, or found out by walking against it."""
        return 'locked' in self.doors.values() or self.epoch in self.blocked.values()

    def dead_ways(self):
        """Edges that do not let the team through now although the Atlas has no door there."""
        return {way for way, epoch in self.blocked.items() if epoch == self.epoch and way not in self.atlas.doors}

    def entered_pins(self):
        return self.pins & self.walked_ever - self.dead_pins

    def routes(self, start):
        """tile -> (Morale, tile before, action) of the cheapest way; a teleport works from anywhere."""
        best, heap = {start: (0.0, None, None)}, [(0.0, start)]
        for pin in self.entered_pins() - {start}:
            best[pin] = TELEPORT, start, 'teleport'
            heapq.heappush(heap, (TELEPORT, pin))
        while heap:
            cost, tile = heapq.heappop(heap)
            if cost > best[tile][0]:
                continue
            near = [(cost + WALK + (0 if step(tile, way) in self.walked_now else FRESH), step(tile, way), way)
                    for way in sorted(self.ways(tile)) if not self.shut(tile, way)]
            if tile in self.links and tile not in self.dead_gates:
                near.append((cost + GATE, self.links[tile], 'gate'))
            for total, other, action in near:
                if total < best.get(other, (1e9,))[0]:
                    best[other] = total, tile, action
                    heapq.heappush(heap, (total, other))
        return best

    @staticmethod
    def first(best, goal):
        """(action, tile it leads to) at the start of the way to the goal, None when the team stands there."""
        act = None
        while best[goal][1] is not None:
            _, before, action = best[goal]
            act, goal = (action, goal), before
        return act

    def left(self):
        return self.tiles - self.walked_ever

    def progress(self):
        """Only grows. An endless walk shows up as legs with the same value."""
        return tuple(map(len, (self.walked_ever, self.walked_now, self.dropped, self.knocked, self.used, self.links,
                               self.dead_gates, self.dead_pins, self.blocked, self.tiles))) + (
            self.epoch, sum(self.failed.values()), sum(self.opened.values()))

    def kept(self):
        """What stays in the game after leaving, and the tiles tried so far."""
        return (len(self.walked_ever), sum(now == 'open' for now in self.doors.values()), len(self.used),
                len(self.knocked), len(self.walked_run), self.best_rate)

    # decision
    def goals(self, best):
        """(kind, goals) in order; inside a group the cheapest first."""
        now, left = self.progress(), self.left()

        def near(tiles):
            tiles = sorted({t for t in tiles if t in best and self.given_up.get(t) != now}, key=lambda t: (best[t][0], t))
            tie = [t for t in tiles if best[t][0] == best[tiles[0]][0]]
            return sorted(tie, key=lambda t: (self._branch(t, left), t)) + tiles[len(tie):]
        yield 'new', near(left)
        yield 'gate', near(self.gates - set(self.links) - self.dead_gates)
        if not self.closed():
            return
        keys = self.keys - self.used - self.silent
        opens = {self.atlas.doors[door] for door in self.atlas.doors if self.doors.get(door, 'locked') != 'open'}
        yield 'key', near(keys & opens)
        yield 'key', near(keys - opens)
        yield 'knock', near(t for tile, way in self._untried_doors() for t in (tile, step(tile, way)))
        yield 'patrol', near(self.tiles - self.walked_run)

    def _tries(self):
        return len(self.used), sum(self.opened.values())

    def _untried_doors(self):
        """A door read as locked is walked against once before giving up, and again after something opened."""
        return [door for door, now in self.doors.items() if now != 'open' and self.knocked.get(door) != self._tries()]

    def _branch(self, tile, left):
        """Unwalked tiles (`left`) in the branch of `tile`: a short spur first saves the walk back to it."""
        seen, todo = {tile}, [tile]
        while todo:
            at = todo.pop()
            for way in STEPS:
                other = step(at, way)
                if other in left and other not in seen and not self.shut(at, way):
                    seen.add(other)
                    todo.append(other)
        return len(seen)

    def decide(self):
        if len(self.diff) > MAX_DIFF:
            return 'end', 'changed', {'tiles': sorted(self.diff)}
        if self.pos is None:
            return ('end', 'lost', {}) if self.lost >= LOST_LIMIT else ('look', 'position')
        if self.rate == 100:
            return 'end', 'done', {}
        if self.pos in self.keys - self.used - self.silent and self.closed():
            return 'key', self.pos
        best = self.routes(self.pos)
        for kind, goals in self.goals(best):
            for goal in goals:
                act = self._towards(kind, goal, best)
                if act:
                    return act
        if self.checked != self.progress():     # a door may have opened in a battle
            self.checked = self.progress()
            return 'look', 'all'
        if self.dropped and not self.doubted:   # Explore Rate below 100 %: dropped tiles get one more chance
            self.doubted = True
            self.tiles |= self.dropped
            self.dropped.clear()
            return 'look', 'all'
        new = {t for t, looks in self.odd.items() if looks > 1 and t not in self.tiles | self.tested and self.ways(t)}
        if new:                                 # the Atlas may lack a tile the game shows
            self.tested |= new
            self.tiles |= new
            return 'look', 'all'
        again = self.dead_ways() - self.reopened
        if again:                               # the game may just not have answered
            for way in again:
                del self.blocked[way]
            self.reopened |= again
            return self.decide()
        return 'end', 'partly', {}

    def _towards(self, kind, goal, best):
        if goal == self.pos:
            if kind == 'gate':
                return 'gate', goal, (kind, goal)
            if kind == 'knock':
                door = next(door for door in self._untried_doors() if goal in (door[0], step(*door)))
                self.knocked[door] = self._tries()
                return 'go', door[1] if door[0] == goal else OPPOSITE[door[1]], (kind, goal)
            return None
        key = goal, self.progress()
        started, self.asked[key] = self.asked.get(key) != self.legs, self.legs
        if started and best[goal][0] >= self.nearest.get(key, 1e9):     # asked again without a leg in between: a pause
            self.fails[key] += 1
            if self.fails[key] >= GOAL_TRIES:
                self.given_up[goal] = self.progress()
                return None
        self.nearest[key] = min(best[goal][0], self.nearest.get(key, 1e9))
        action, to = self.first(best, goal)
        if action == 'teleport':
            return 'teleport', to, (kind, goal)
        if action == 'gate':
            return 'gate', self.pos, (kind, goal)
        return 'go', action, (kind, goal)

    def exit_pin(self, without=()):
        """The waypoint to leave by: nearest to what comes next, else to the team; None without an entered one."""
        pins = self.entered_pins() - set(without)
        now, self.walked_now = self.walked_now, set()       # monsters are back after entering again
        found = []
        for pin in pins:
            best = self.routes(pin)
            rank = next(((k, best[goals[0]][0]) for k, (_, goals) in enumerate(self.goals(best)) if goals), (99, 0.0))
            away = max(abs(pin[0] - self.pos[0]), abs(pin[1] - self.pos[1])) if self.pos else 0
            found.append((*rank, away, pin))
        self.walked_now = now
        return min(found)[-1] if found else None

    def entry_lost(self, sure=True):
        """Out of the maze after a lost battle. True when STALE_ENTRIES entries in a row brought nothing new. `sure`: False
        when the last leg was not read; such an entry counts once the next one has shown nothing new either."""
        if self.kept() != self.entry_kept:
            self.stale, self.unsure = 0, False
        else:
            self.stale += sure + self.unsure
            self.unsure = not sure
        return self.stale >= STALE_ENTRIES
