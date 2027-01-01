"""The 100 % mode: LabyrinthBot drives the screens, explorer.py decides where to go, maze_map.py reads the big map.

Only Areas whose Atlas has nothing to tap in the maze itself (no Barrier Stone, no Warp Gate). One entry ends with a lost
battle: free Retry, teleport to a waypoint, leave by its Clear Portal, enter again. Nothing is tapped on the map but an
empty spot to drag it, the white pin of an entered waypoint and Close."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from atlas import ATLASES
from explorer import TELEPORT, Explorer
import maze_map
from laby import (ANSWER_WAIT, MAP_CLOSE, MINIMAP_TAP, PORTAL_WAIT, RELEASE_AREA, RELEASE_LABYRINTH, SETTLE_DEFAULT, TAPS,
                  Finished, LabyrinthBot, t)
import tap_random

MAP_GAP = 0.15          # s between two pictures of the map that must agree
MAP_DRAGS = 8           # per opening of the map
PIN_ROOM = 23           # px around the middle of a pin that a drag brings in sight: the whole pin, to recognise it
PIN_TAP_ROOM = 5        # enough for a tap when the whole white pin is seen already
LOST_TAPS = 6           # taps on one direction that another screen swallowed, without any progress
LOWEST_MORALE = -50
MOVED_BY_OTHERS = ('skip', 'story_skip', 'tutorial', 'popup', 'map', 'camp_scene', 'camp_topic', 'camp_dialog')
PROGRESS_LOST = 3       # more tiles than this read as not walked again: leaving the maze lost them
RATE_DOUBT = 3          # more tiles than this read as not walked: an Explore Rate of 100 % was misread


@dataclass
class Jump:
    """A teleport whose end is not confirmed yet."""
    pin: tuple
    morale: int | None      # before it
    sent: bool = False      # Confirm was pressed
    looked: bool = False    # the wait for the team to leave, or for the Clear Portal label, is over
    left: bool = False      # it was seen leaving


class ExploreBot(LabyrinthBot):
    def __init__(self, *args, maps=None, **kw):
        self.entries = 1
        super().__init__(*args, **kw)
        self.atlas = ATLASES[RELEASE_LABYRINTH, RELEASE_AREA]
        if self.atlas.keys or self.atlas.pairs:
            raise ValueError(f'{self.atlas.title}: objects to tap are not supported')
        self.route = None
        self.explorer = Explorer(self.atlas)
        self.maps = maps or maze_map.MazeMap(self.vision.t['map_pin'])
        self.surveyed = False
        self.count()

    def reset_entry(self):
        super().reset_entry()
        self.plan = None            # the decision being carried out; decide() counts its calls, so ask once per state
        self.way = self.jump = None
        self.map_opened = False     # by the tool, not dragged or read yet
        self.map_edges = set()      # maze_map.directions() in which the open map goes no further
        self.sure = True            # nothing but the walk itself moved the team
        self.fights = 0
        self.ending = None
        self.exit_looks, self.bad_pins, self.missed = 0, set(), Counter()       # missed: pin -> failed tries to leave by it
        self.unlabelled = set()     # waypoints where the team stands and no Clear Portal label came
        self.under_way = False      # left a stop, and neither the next stop nor the map told yet where the team got to
        self.lost_taps = Counter()
        self.odd_stop = None
        self.kept = None            # tiles walked before this entry, until the map was read once

    def start_afresh(self):
        super().start_afresh()
        self.forget_plan()
        self.map_opened = self.sure = False
        if self.jump and self.jump.sent:
            self.jump.looked = not self.exiting
        else:
            self.drop_jump()

    def drop_jump(self):
        """From here on a waypoint popup is not the tool's own."""
        self.jump, self.pin_tapped = None, False

    def forget_plan(self):
        if self.plan and self.plan[:2] == ('look', 'all'):
            self.surveyed = False           # the explorer asks for it once
        self.plan = None

    # progress
    def walked(self):
        x = self.explorer
        return len(x.tiles) - len(x.left())

    def count(self):
        self.counts = self.walked(), len(self.explorer.tiles)

    def progress(self):
        walked, total = self.counts
        share = walked / total
        return (t('exiting') if self.exiting else t('exploring_tiles', walked=walked, total=total, n=self.entries)), share

    def place(self):
        return {'tiles': f'{self.walked()}/{len(self.explorer.tiles)}', 'at': self.explorer.pos, 'entry': self.entries,
                'rate': self.explorer.rate}

    # hooks of LabyrinthBot
    def see(self, img):
        s = super().see(img)
        if s in MOVED_BY_OTHERS:
            self.sure = False
        return s

    def pause_point(self):
        paused = super().pause_point()
        if paused:                  # the player may have moved the team
            self.drop_jump()
            self.explorer.leg = None
            self.explorer.lose_place()
            self.forget_plan()
            self.pending_move = False
        return paused

    def may_leave(self):
        return self.exiting

    def watch_last_leg(self, img):
        """Only the fixed route ends at a known portal."""

    def battle_joined(self):
        if self.pending_move and not self.way_unsure:
            self.trace('move confirmed by a battle')
            self.advance_route()

    def advance_route(self):
        if self.explorer.pos is not None:
            self.explorer.set_out(self.way)
        self.sure, self.fights, self.plan, self.under_way = True, self.battles + self.losses, None, True
        self.count()
        self.left_stop()

    def way_shut(self, d):
        self.trace(f'{d} is shut at {self.explorer.pos}')
        self.explorer.no_move(d)
        self.pending_move, self.way_taps, self.plan = False, 0, None

    def free_retry_used(self):
        """The team stands somewhere on its last leg, not where that started."""
        super().free_retry_used()
        self.drop_jump()
        self.explorer.lose_place()
        self.plan = None

    def teleporting(self):
        if self.jump:
            self.jump.sent = True
            self.unlabelled.discard(self.jump.pin)
        self.explorer.leg = None
        self.explorer.legs += 1
        self.log(t('log_waypoint' if self.exiting else 'log_teleport'))

    # at a stop
    def at_junction(self, img, options):
        stop = self.settled(options)
        if stop is None:
            return
        img, options = stop
        x = self.explorer
        if self.jump and not self.jump_over(options):
            return
        morale = self.read_morale()
        if not self.jump:
            self.settle_place(options, morale)
        if self.camps(morale):
            return
        if self.plan is None:
            self.plan = x.decide()
            self.trace(f'plan {self.plan} {self.place_text()}')
        act = self.plan[0]
        if act == 'go':
            self.walk(img, self.plan[1], options, morale)
        elif act == 'end':
            self.end(img, *self.plan[1:])
        else:
            self.open_map()

    def settle_place(self, options, morale):
        """Brings the explorer's place up to date with the buttons of this stop."""
        x = self.explorer
        if self.pending_move:                   # tapped, then another screen: nobody saw whether the team left
            x.leg = (x.pos, self.way) if x.pos else None
            tap = x.pos, self.way, x.progress()
            self.lost_taps[tap] += 1
            if self.lost_taps[tap] >= LOST_TAPS:
                raise self.failure('err_stuck', self._image, 'stuck', what=self.way, n=LOST_TAPS)
            self.pending_move = self.way_unsure = False
            self.way_taps = 0
            self.forget_plan()
            x.lose_place(options)
        elif x.leg and x.pos is not None:
            before, spent = self.way_before, None
            if (self.fights == self.battles + self.losses and None not in (before, morale)
                    and before > morale > LOWEST_MORALE):
                spent = before - morale
            x.arrived(options, self.sure, spent)
            self.under_way = x.pos is None
            self.trace(f'arrived: buttons={"".join(sorted(options))} spent={spent} sure={self.sure} at={x.pos}')
            self.plan = None
        elif x.pos is None or set(options) != x.ways_now:
            x.lose_place(options)
            self.forget_plan()

    def walk(self, img, d, options, morale):
        x = self.explorer
        if d not in options:
            self.way_shut(d)
            return
        if d != self.way:
            self.way, self.way_taps = d, 0
        if not self.way_taps:
            self.log(t('log_explore_step', dir=d, n=self.walked(), total=len(x.tiles)))
        self.go(d, options, morale)

    def end(self, img, code, info):
        if code in ('changed', 'lost'):
            self.trace(f'explorer ended: {code} {info}')
            raise self.failure({'changed': 'err_map_changed', 'lost': 'err_map_lost'}[code], img, f'map_{code}')
        self.ending, self.exiting, self.plan = code, True, None
        self.trace(f'explorer ended: {code} left={sorted(self.explorer.left())} doors={self.explorer.doors}')

    def jump_over(self, options):
        """True once it is settled where the team stands after a teleport, or that only the map can tell."""
        x, jump = self.explorer, self.jump
        if not jump.sent:
            self.drop_jump()
            self.plan = None
            x.teleport_failed(jump.pin)
            return True
        if not jump.looked:
            self.way_tapped_at = self.game_time()
            moved = self.moved(options, jump.morale)
            if moved is None:
                return False
            jump.looked, jump.left = True, bool(moved)
            if moved:
                return False
        morale = self.read_morale()
        self.plan = None
        if jump.left and None not in (jump.morale, morale) and jump.morale - morale == TELEPORT:
            self.drop_jump()
            x.landed(jump.pin, options)
        else:
            x.lose_place(options)
        self.trace(f'teleport to {jump.pin}: Morale {jump.morale} -> {morale} seen leaving={jump.left} at={x.pos}')
        return True

    # the big map
    def open_map(self):
        def opened():
            self.map_opened, self.map_edges = True, set()
        self.act(MINIMAP_TAP, self.on_screen('explore'), 'what_minimap', spread=(6, 6), on_tap=opened)

    def close_map(self):
        self.act(MAP_CLOSE, self.on_screen('map'), 'Close')

    def read_map(self, opened):
        """(picture, reading) once two pictures in a row show the same; None after ANSWER_WAIT s or on another screen."""
        before, since = None, self.game_time()
        while True:
            img = self.grab()
            if self.see(img) != 'map':
                return None
            state = self.maps.read(img, self.atlas, opened)
            same = maze_map.agree(before, state)
            if same:
                return img, same
            if self.waited(since) >= ANSWER_WAIT:
                return None
            before = state
            self._stop.wait(MAP_GAP)

    def read_rate(self, img, state):
        rate = self.vision.explore_rate(img)
        again = self.grab()
        if rate is None or self.see(again) != 'map' or self.vision.explore_rate(again) != rate:
            return None
        return None if rate == 100 and len(state.fresh) > RATE_DOUBT else rate

    def move_map(self, img, state, points, room=maze_map.TILE_ROOM):
        """Drags the map to bring `points` (px) in sight. (picture, reading) after it; None: no way, or it was not read."""
        plan = maze_map.plan_drag(img, state, self.atlas.tiles, self.atlas.pins, points, room, self.map_edges)
        if plan is None:
            self.trace('no way to drag the map')
            return None
        (x, y), (dx, dy) = plan
        if self.cfg.tap_offset:
            near = tap_random.jitter(x, y, (6, 6))
            if maze_map.free(img, *near, maze_map.GRIP_EDGE - 6):
                x, y = near
        self.pause(SETTLE_DEFAULT)
        if not self.drag((x, y), (x + dx, y + dy), self.on_screen('map'), 'map'):
            return None
        after = self.read_map(opened=False)
        if after is None:
            self.trace('the map was not read after the drag')
            return None
        moved = [b - a for a, b in zip(state.origin, after[1].origin)]
        self.trace(f'map dragged by ({moved[0]:.0f}, {moved[1]:.0f}), asked for ({dx}, {dy})')
        for way in maze_map.directions(dx, dy):
            if moved[way[0]] * way[1] < abs((dx, dy)[way[0]]) / 2:
                self.map_edges.add(way)
        return after

    def survey(self, img, state):
        """Looks at the parts outside the view too. (picture, last reading or None, everything read)."""
        whole, looked = state, set()
        for _ in range(MAP_DRAGS):
            looked |= maze_map.in_sight(img, state, self.atlas.tiles)
            todo = self.atlas.tiles - looked
            if not todo:
                break
            after = self.move_map(img, state, [state.px(tile) for tile in sorted(todo)])
            if after is None:
                self.trace(f'not looked at: {sorted(todo)}')
                return img, None, whole
            img, state = after
            whole = maze_map.joined(whole, state)
        return img, state, whole

    def handle_map(self, img):
        if not self.map_opened:
            self.close_map()
            return
        self.map_opened = False
        x = self.explorer
        got = self.read_map(opened=True)
        if got is None or got[1].pos is None and not self.exiting:
            self.trace(f'map not read, {"no reading" if got is None else "the team is not on a tile"}, '
                       f'{x.lost + 1} times in a row')
            self.save_debug(self._image, 'map_unread')
            x.not_placed()
            x.lose_place()
            self.exit_looks += self.exiting
            self.forget_plan()
            self.close_map()
            return
        img, state = got
        if self.exiting:
            self.leave_by_pin(img, state)
            return
        if self.odd_buttons(state):
            self.close_map()
            return
        rate, whole = self.read_rate(img, state), state
        if not self.surveyed or self.plan and self.plan[:2] == ('look', 'all'):
            img, state, whole = self.survey(img, state)
            self.surveyed = True
        self.learn(whole, rate)
        if self.plan is None:
            self.plan = x.decide()
            self.trace(f'plan {self.plan} {self.place_text()}')
        if self.plan[0] == 'teleport' and state is not None:
            self.teleport(img, state, self.plan[1])
        else:
            self.close_map()

    def odd_buttons(self, state):
        """The buttons of this stop are not those of the tile on the map: the team walked on in between, or the maze differs.
        Believed only when a second look says the same."""
        x = self.explorer
        seen = state.pos, frozenset(x.ways_now or ())
        if not x.ways_now or x.ways(state.pos) == x.ways_now or self.odd_stop == seen:
            return False
        self.trace(f'map: at {state.pos} the buttons should be {"".join(sorted(x.ways(state.pos)))}, '
                   f'seen {"".join(sorted(x.ways_now))}: looking again')
        self.odd_stop = seen
        x.lose_place()
        self.forget_plan()
        return True

    def learn(self, state, rate):
        """Hands one reading to the explorer. The plan stays only when it was a teleport and nothing changed."""
        x = self.explorer
        self.trace(f'map: at {state.pos} walked={len(state.walked)} fresh={len(state.fresh)} unread={len(state.unread)} '
                   f'missing={sorted(state.missing)} extra={sorted(state.extra)} reached={sorted(state.reached)} '
                   f'doors={state.doors} rate={rate}')
        if self.kept is not None:
            gone = self.kept & state.fresh
            self.kept = None
            if len(gone) > PROGRESS_LOST:
                self.trace(f'tiles not walked any more: {sorted(gone)}')
                raise self.failure('err_progress_lost', self._image, 'progress_lost', n=len(gone))
        jump, self.under_way = self.jump, False
        self.drop_jump()
        if jump and state.pos != jump.pin:
            x.teleport_failed(jump.pin)
        before = x.pos, x.progress()
        x.see_map(state, rate)
        if not (self.plan and self.plan[0] == 'teleport' and before == (x.pos, x.progress()) and x.rate != 100):
            self.plan = None
        self.count()
        self.on_update(self)

    def teleport(self, img, state, pin):
        """Taps the white pin; the popup it opens is answered by handle_popup()."""
        is_map = self.on_screen('map')
        for _ in range(MAP_DRAGS):
            at = maze_map.pin_at(state, pin)
            if maze_map.free(img, *at, PIN_ROOM) or maze_map.free(img, *at, PIN_TAP_ROOM) and self.maps.white(img, at):
                break
            after = self.move_map(img, state, [at], PIN_ROOM)
            if after is None:
                return self.pin_failed(pin)
            img, state = after
        else:
            return self.pin_failed(pin)
        self.pause(SETTLE_DEFAULT)
        if not self.click(at, lambda im: is_map(im) and self.maps.white(im, at), 'waypoint', strict=False, spread=(4, 4),
                          why=lambda: f'no white pin there, screen={self._seen or "unknown"}'):
            return self.pin_failed(pin)
        self.pin_tapped, self.jump, self.plan = True, Jump(pin, self.morale), None
        if self.wait_answer(is_map, self.on_other_screen('map')) is None:
            self.pin_failed(pin)

    def pin_failed(self, pin):
        self.trace(f'waypoint {pin} could not be used')
        self.drop_jump()
        self.plan = None
        if self.exiting:
            self.pin_missed(pin)
        else:
            self.explorer.teleport_failed(pin)
        self.close_map()

    def pin_missed(self, pin):
        self.missed[pin] += 1
        if self.missed[pin] >= TAPS:
            self.bad_pins.add(pin)

    # leaving and entering again
    def head_for_exit(self, img):
        """Auto off before anything is waited for, or the team walks back into the old fight."""
        x, v, jump = self.explorer, self.vision, self.jump
        if v.portal_label(img) is None:
            seen = None
            self.set_auto(False)
            if jump and not jump.sent:
                self.drop_jump()
                self.pin_missed(jump.pin)
            elif jump and not jump.looked or not jump and x.pos in x.pins - self.unlabelled:
                seen = self.wait_for(lambda im: v.portal_label(im) is not None, PORTAL_WAIT)
                if seen is None:
                    self.trace(f'Clear Portal label not seen in {PORTAL_WAIT:.0f} s')
                    if jump:
                        jump.looked = True          # the map tells whether the team is there
                    else:
                        self.unlabelled.add(x.pos)
            img = self.grab() if seen is None else seen
        if v.portal_label(img) is not None:
            self.tap_portal(img)
            return
        if self.see(img) != 'explore':
            return
        if self.exit_looks >= TAPS:
            self.no_exit(img)
        self.log(t('log_open_map'))
        self.open_map()

    def leave_by_pin(self, img, state):
        x, jump = self.explorer, self.jump
        self.drop_jump()
        x.lose_place()
        if jump:
            self.pin_missed(jump.pin)
        rate = self.read_rate(img, state)
        if state.pos is None:
            x.see_rate(rate)
        else:
            self.learn(state, rate)
            if state.pos in x.entered_pins() - self.unlabelled:
                self.close_map()        # head_for_exit() waits for the label there, after a teleport once more
                return
        pin = x.exit_pin(without=self.bad_pins | {state.pos}) or x.exit_pin(without=self.bad_pins)
        if pin is not None:
            self.teleport(img, state, pin)
        elif x.entered_pins() or self.ending:
            self.no_exit(img)
        else:                       # no waypoint entered so far: fight on, the next loss ends the entry by Leave
            self.exiting, self.auto_checked = False, 0.0
            self.log(t('log_no_waypoint_yet'), 'warn')
            self.close_map()

    def no_exit(self, img):
        if self.ending or self.explorer.rate == 100:
            self._finish()
        raise self.failure('err_no_portal', img, 'no_exit')

    def _finish(self):
        """Out of the maze: the end of the run, or the next entry after a lost battle."""
        x = self.explorer
        left = len(x.left())
        if not self.ending and (self.exiting or self.leaving) and (x.rate == 100 or not left and not x.diff):
            self.ending = 'done'
            x.rate = 100 if x.rate == 100 else None     # read before the last tiles were walked
        if self.ending:
            shown = '?' if x.rate is None else x.rate
            if self.ending == 'done' or not left:
                raise Finished('done_explored', rate=shown, battles=self.battles, entries=self.entries)
            raise Finished('done_partly', 'stopped', rate=shown, left=left,
                           doors=sum(now == 'locked' for now in x.doors.values()) + len(x.dead_ways()))
        if not (self.exiting or self.leaving):
            raise Finished('err_left_early', 'failed')
        if x.entry_lost(sure=not self.under_way):
            raise Finished('done_no_progress', 'stopped', n=x.stale, left=left)
        x.new_entry()
        self.entries += 1
        self.reset_entry()
        self.kept = set(x.walked_ever)
        self.vision.forget_names()
        self.log(t('log_enter_again', n=self.entries, walked=self.walked(), total=len(x.tiles)))
        self.on_update(self)
