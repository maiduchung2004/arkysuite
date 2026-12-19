"""Follow guide routes of Auto Labyrinth (pure logic: no game, no image).

A route is the ordered list of the junctions where the game's Auto stops. Each step is recognised by the exact set of
direction buttons it shows, and says which button to tap. The tool never reads the map grid for these routes.

- The step moves on only after the tapped direction really moved the team (the bot calls advance()).
- The same set shown again (after a battle, a camp or the talk) is still the same step.
- Any other set stops the run (RouteUnexpected); there is no fallback to normal exploring.
- After the last step the route expects the boss battle, its story and then the Clear Portal room.
"""
from __future__ import annotations

from dataclasses import dataclass

DIRECTIONS = ('N', 'E', 'W', 'S')


@dataclass(frozen=True)
class Step:
    ways: frozenset          # direction buttons the junction shows
    go: str                  # button to tap
    npc: str | None = None   # NPC name shown in the speech box here (advisory: logged, never a reason to stop)
    talk: bool = False       # tap the NPC's "..." bubble first (at most TALK_TRIES times), then go

    def __post_init__(self):
        object.__setattr__(self, 'ways', frozenset(self.ways))
        if self.go not in self.ways or not self.ways <= set(DIRECTIONS):
            raise ValueError(f'bad route step {sorted(self.ways)} -> {self.go}')


TALK_TRIES = 4

# Tirel Castle in Chaos, Area 1 (Hall of Silence). Then: boss battle (Elson) -> story -> Clear Portal room.
TIREL_AREA1 = (
    Step({'N', 'W'}, 'N', npc='Crozet'),
    Step({'N', 'E', 'W', 'S'}, 'N', npc='Iseria'),
    Step({'S'}, 'S', npc='Aither', talk=True),    # dead end: talk to Aither, then back S
    Step({'N', 'E', 'W', 'S'}, 'W'),
    Step({'N', 'E', 'W'}, 'W'),                    # bottom-left 3-way
    Step({'E'}, 'E'),                              # Gold Chest dead end (the chest opens by itself)
    Step({'N', 'E', 'W'}, 'N'),                    # -> Elson
)

ROUTES = {('tirel', 1): TIREL_AREA1}


class RouteUnexpected(Exception):
    """The junction shows a set of buttons the route does not expect here."""

    def __init__(self, ways, expected=None):
        self.ways = frozenset(ways)
        self.expected = expected
        super().__init__(''.join(d for d in DIRECTIONS if d in self.ways) or '-')


def dirs_text(ways):
    """'NEWS'-ordered text of a set of directions ('-' when empty)."""
    return ''.join(d for d in DIRECTIONS if d in ways) or '-'


class RouteTracker:
    """Where the team is on a route. index = the step the next junction must match."""

    def __init__(self, steps=TIREL_AREA1):
        self.steps = tuple(steps)
        self.index = 0
        self.talk_tries = 0

    @property
    def total(self):
        return len(self.steps)

    @property
    def done(self):
        """Every junction is behind: the boss, its story and the Clear Portal room come next."""
        return self.index >= len(self.steps)

    @property
    def step(self):
        return None if self.done else self.steps[self.index]

    def check(self, ways):
        """The Step for a stable set of buttons, or RouteUnexpected. The same set again is the same step."""
        ways = frozenset(ways)
        step = self.step
        if step is None or ways != step.ways:
            raise RouteUnexpected(ways, None if step is None else step.ways)
        return step

    def wants_talk(self, bubble_seen):
        """True if the bot should tap the NPC bubble now (talk step, bubble showing, tries left)."""
        step = self.step
        return bool(step and step.talk and bubble_seen and self.talk_tries < TALK_TRIES)

    def talked(self):
        self.talk_tries += 1

    def advance(self):
        """The tapped direction moved the team: the next junction must match the next step."""
        if self.done:
            raise RouteUnexpected(frozenset())
        self.index += 1
        self.talk_tries = 0
