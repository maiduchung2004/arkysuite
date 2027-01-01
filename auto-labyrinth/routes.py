"""Pure logic: no game, no image. A junction is matched by its exact set of direction buttons; the step advances
only after the team moved (advance()), so the same set shown again is the same step.
Any other set stops the run (RouteUnexpected): never fall back to normal exploring."""
from __future__ import annotations

from dataclasses import dataclass

DIRECTIONS = ('N', 'E', 'W', 'S')


@dataclass(frozen=True)
class Step:
    ways: frozenset
    go: str
    npc: str | None = None
    talk: bool = False

    def __post_init__(self):
        object.__setattr__(self, 'ways', frozenset(self.ways))
        if self.go not in self.ways or not self.ways <= set(DIRECTIONS):
            raise ValueError(f'bad route step {sorted(self.ways)} -> {self.go}')


TALK_TRIES = 3

TIREL_AREA1 = (
    Step({'N', 'W'}, 'N', npc='Crozet'),
    Step({'N', 'E', 'W', 'S'}, 'N', npc='Iseria'),
    Step({'S'}, 'S', npc='Aither', talk=True),
    Step({'N', 'E', 'W', 'S'}, 'W'),
    Step({'N', 'E', 'W'}, 'W'),
    Step({'E'}, 'E'),
    Step({'N', 'E', 'W'}, 'N'),
)

ROUTES = {('tirel', 1): TIREL_AREA1}


class RouteUnexpected(Exception):
    def __init__(self, ways, expected=None):
        self.ways = frozenset(ways)
        self.expected = expected
        super().__init__(''.join(d for d in DIRECTIONS if d in self.ways) or '-')


def dirs_text(ways):
    return ''.join(d for d in DIRECTIONS if d in ways) or '-'


class RouteTracker:
    def __init__(self, steps=TIREL_AREA1):
        self.steps = tuple(steps)
        self.index = 0
        self.talk_tries = 0

    @property
    def total(self):
        return len(self.steps)

    @property
    def done(self):
        return self.index >= len(self.steps)

    @property
    def step(self):
        return None if self.done else self.steps[self.index]

    def check(self, ways):
        ways = frozenset(ways)
        step = self.step
        if step is None or ways != step.ways:
            raise RouteUnexpected(ways, None if step is None else step.ways)
        return step

    @property
    def last_leg(self):
        return self.index == len(self.steps) - 1

    def moved_on(self, ways, portal_seen):
        """After a direction was tapped. True: these buttons show the next stop, False: still the same one, None: neither.
        `portal_seen` is a function, asked only after the last step: its stop has no buttons of its own in the route."""
        ways = frozenset(ways)
        if ways == self.step.ways:
            return False
        if self.last_leg:
            return True if portal_seen() else None
        return True if ways == self.steps[self.index + 1].ways else None

    def wants_talk(self, bubble_seen):
        step = self.step
        return bool(step and step.talk and bubble_seen and self.talk_tries < TALK_TRIES)

    def talked(self):
        self.talk_tries += 1

    def advance(self):
        if self.done:
            raise RouteUnexpected(frozenset())
        self.index += 1
        self.talk_tries = 0
