import collections
import inspect
import itertools
import os
from pathlib import Path
import random
import re
import sys
from types import SimpleNamespace
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent
sys.path.insert(0, str(HERE))
import _common  # noqa: E402,F401
import numpy as np  # noqa: E402

import bot_base  # noqa: E402
import run_waits  # noqa: E402
import build_assets  # noqa: E402
import laby  # noqa: E402
import routes  # noqa: E402
from base_layout import layout, load_frame  # noqa: E402


def _key_text(key, **kw):
    return key + (' ' + ' '.join(f'{k}={v}' for k, v in sorted(kw.items())) if kw else '')


laby.t = _key_text
laby.LabyrinthBot.t = staticmethod(_key_text)
laby.keep_awake = lambda on: None
laby._read_labyrinth_title = lambda crop: None

LEAVE_BOX = (20, 473, 144, 520)
LOBBY_X0 = 150
RETRY_BOX = (737, 472, 940, 520)
RETRY_POP_CONFIRM_BOX = (442, 370, 640, 416)
RETRY_POP_CANCEL_BOX = (318, 370, 436, 416)
POPUP_CONFIRM_BOX = (487, 350, 635, 393)
POPUP_CANCEL_BOX = (326, 350, 474, 393)
STORY_CONFIRM_BOX = (487, 322, 635, 367)
SELECT_TEAM_BOX = (700, 472, 940, 520)
START_BOX = (694, 472, 940, 520)
MVP_CONFIRM_BOX = (813, 472, 940, 518)
SKIP_TUTORIAL_BOX = (812, 8, 952, 42)
AUTO_BOX = (825, 5, 865, 45)
MINIMAP_BOX = (0, 0, 165, 96)
MAP_CLOSE_BOX = (700, 474, 938, 520)
PIN = (321, 260)
PORTAL_LABEL = (478, 198)
AITHER_BUBBLE = (435, 205)


def inside(pt, box):
    return laby.inside(pt, box)


class Clock:
    LIMIT = 3600.0

    def __init__(self):
        self.start = self.now = 1_000_000.0

    def time(self):
        return self.now

    monotonic = perf_counter = time

    monotonic = time

    def sleep(self, secs):
        self.now += max(float(secs), 0.01)
        if self.now - self.start > self.LIMIT:
            raise RuntimeError('fake clock ran for over an hour: the bot loops')


class FakeEvent:
    def __init__(self, clock):
        self.clock, self.flag = clock, False

    def wait(self, secs=None):
        self.clock.sleep(secs or 0.01)
        return self.flag

    def set(self):
        self.flag = True

    def is_set(self):
        return self.flag


class Frame(np.ndarray):
    """A 1-pixel-high frame as wide as the base frame; the fake vision reads `state`."""


class Game:
    """Tiny model of the game screens. state: dict with 'screen' and screen data; `then` = (at, next state)."""
    WALK = 1.0
    BATTLE = 3.0

    def __init__(self, clock, *, start='area_select', tutorial=False, assign=False, after_skip_tutorial='story_skip',
                 losses=(), sets=None, aither_bubble=True, bubble_stays=False, free_vanish=False,
                 second_defeat_free=False, retry_popup_free=True, entry=None, story_after=(), gap_before_boss=0.0,
                 confirm_ignored=0, popup_free_vanish=False, start_pin=True, waypoint_confirm=True, fade=False,
                 confirm_frames=None, bubble_jump=False, label_drift=0, wander=False, label_bob=False, walk_to_portal=False):
        self.clock = clock
        self.taps = []
        self.forbidden = []
        self.auto = False
        self.battle_auto = False
        self.battle_auto_seen_off_at = []
        self.counter = 0
        self.tutorial, self.assign = tutorial, assign
        self.after_skip_tutorial = after_skip_tutorial
        self.losses = list(losses)
        self.sets = sets or [s.ways for s in routes.TIREL_AREA1]
        self.goes = [s.go for s in routes.TIREL_AREA1]
        self.aither_bubble, self.bubble_stays = aither_bubble, bubble_stays
        self.free_vanish = free_vanish
        self.second_defeat_free = second_defeat_free
        self.retry_popup_free = retry_popup_free
        self.entry, self.story_after, self.gap_before_boss = entry, set(story_after), gap_before_boss
        self.confirm_ignored, self.popup_free_vanish = confirm_ignored, popup_free_vanish
        self.start_pin = start_pin
        self.waypoint_confirm = waypoint_confirm
        self.fade = fade
        self.confirm_frames = confirm_frames
        self.bubble_jump = bubble_jump
        self.label_drift = label_drift
        self.label_bob = label_bob
        self.wander = wander
        self.walk_to_portal = walk_to_portal
        self.bubble_reads = self.label_reads = 0
        self.gi = 0
        self.exiting = False
        self.then = None
        self.state = {}
        self.show(self.start_state(start))

    def start_state(self, name):
        return {'area_select': {'screen': 'area_select'}, 'team': {'screen': 'team'}}.get(name) or self.junction()

    def show(self, state, after=None, then=None):
        self.state = state
        self.then = (self.clock.now + after, then) if after is not None else None

    def junction(self):
        if self.gi >= len(self.sets):
            return {'screen': 'explore', 'compass': {'N', 'S'}, 'portal': PORTAL_LABEL, 'morale': 30}
        ways = set(self.sets[self.gi])
        bubble = AITHER_BUBBLE if self.gi == 2 and self.aither_bubble else None
        return {'screen': 'explore', 'compass': ways, 'bubble': bubble, 'morale': 40}

    def frame(self):
        self.clock.now += 0.02
        if self.then and self.clock.now >= self.then[0]:
            nxt = self.then[1]
            self.then = None
            self.show(*nxt) if isinstance(nxt, tuple) else self.show(nxt)
        self.counter += 1
        f = np.zeros((1, laby.BASE_W, 3), np.uint8).view(Frame)
        f.state = dict(self.state, auto=self.auto, battle_auto=self.battle_auto, n=self.counter,
                       auto_icon_upright=(self.clock.now - self.clock.start) % 0.45 < 0.2)
        if f.state.get('animate'):
            f[:] = (self.counter % 2) * 200
        if f.state.get('confirm_left') is not None:
            left = f.state['confirm_left'] - 1
            self.state = dict(self.state, confirm_left=left, confirm=left > 0 and self.state.get('confirm'))
        if f.state.get('vanish'):
            self.state = dict(self.state, free=False, vanish=False)
        return f

    def tap(self, x, y):
        st = self.state
        self.taps.append((round(x), round(y), st.get('screen'), dict(st)))
        s = st.get('screen')
        if st.get('fading'):
            self.forbidden.append(('tap on a screen fading out after Confirm', s, x, y))
            return
        if s == 'defeat' and inside((x, y), RETRY_BOX) and not st.get('free'):
            self.forbidden.append(('paid Retry', x, y))
        if s == 'retry_popup' and inside((x, y), RETRY_POP_CONFIRM_BOX) and not st.get('free'):
            self.forbidden.append(('Confirm without Free', x, y))
        handler = getattr(self, 'tap_' + str(s), None)
        if handler:
            handler(x, y, st)

    def tap_area_select(self, x, y, st):
        if inside((x, y), SELECT_TEAM_BOX):
            self.show({'screen': 'team'})

    def tap_team(self, x, y, st):
        if not inside((x, y), START_BOX):
            return
        if self.assign:
            self.assign = False
            self.show({'screen': 'auto_assign'}, 5.0, {'screen': 'team'})
            return
        first = self.entry or ({'screen': 'tutorial'} if self.tutorial else self.junction())
        self.show({'screen': None}, 1.0, first)

    def tap_auto_assign(self, x, y, st):
        self.forbidden.append(('tap on Auto Assign', x, y))

    def tap_tutorial(self, x, y, st):
        if inside((x, y), SKIP_TUTORIAL_BOX):
            nxt = self.after_skip_tutorial
            self.show({'screen': 'popup', 'kind': 'other'} if nxt == 'other' else {'screen': nxt})

    def tap_story_skip(self, x, y, st):
        if inside((x, y), STORY_CONFIRM_BOX):
            after = st.get('after') or self.junction()
            self.show(*after) if isinstance(after, tuple) else self.show(after)

    def tap_skip(self, x, y, st):
        if x > 860 and y < 60:
            self.show({'screen': 'story_skip', 'after': st.get('after')})

    def tap_popup(self, x, y, st):
        kind = st.get('kind')
        if kind == 'other':
            self.forbidden.append(('tap on an unknown popup', x, y))
        elif kind == 'portal' and inside((x, y), POPUP_CONFIRM_BOX):
            self.show({'screen': 'clear'})
        elif kind == 'portal' and inside((x, y), POPUP_CANCEL_BOX):
            self.show(self.junction())
        elif kind == 'waypoint' and inside((x, y), POPUP_CANCEL_BOX):
            self.show({'screen': 'map'})
        elif kind == 'waypoint' and inside((x, y), POPUP_CONFIRM_BOX):
            if not st.get('confirm'):
                self.forbidden.append(('Waypoint Confirm without "Confirm"', x, y))
            room = {'screen': 'explore', 'compass': {'N', 'S'}, 'portal': PORTAL_LABEL, 'morale': 27}
            if self.fade:
                self.show({'screen': 'popup', 'kind': 'waypoint', 'confirm': False, 'fading': True}, 0.6,
                          ({'screen': None}, 0.4, room))
            else:
                self.show({'screen': None}, 1.0, room)

    def tap_explore(self, x, y, st):
        if inside((x, y), AUTO_BOX):
            self.auto = not self.auto
            return
        if self.exiting and inside((x, y), MINIMAP_BOX):
            self.show({'screen': 'map'})
            return
        for d, (cx, cy) in laby.COMPASS.items():
            if d in st.get('compass', ()) and abs(x - cx) <= 22 and abs(y - cy) <= 22:
                return self.walk(d, st)
        bubble = st.get('bubble')
        if bubble and abs(x - bubble[0] - 40) <= 20 and bubble[1] + 40 <= y <= bubble[1] + 90:
            if self.bubble_stays:
                return
            after = dict(st, bubble=None)
            self.show({'screen': 'skip', 'after': after})
            return
        portal = st.get('portal')
        if portal and abs(x - portal[0]) <= 40 and portal[1] + 40 <= y <= portal[1] + 140:
            self.show({'screen': 'popup', 'kind': 'portal'})

    def walk(self, d, st):
        if self.gi >= len(self.sets):
            self.forbidden.append(('direction tapped in the portal room', d))
            return
        if d != self.goes[self.gi]:
            self.forbidden.append(('wrong direction', self.gi, d))
        idx = self.gi
        self.gi += 1
        walking = {'screen': 'explore', 'compass': set(), 'morale': 40}
        if self.losses and self.gi == 2:
            self.show(walking, self.WALK, ({'screen': 'battle'}, self.BATTLE, self.defeat_state()))
        elif self.gi == len(self.sets):
            room = self.junction()
            corridor = {'screen': 'explore', 'compass': set(), 'morale': room['morale'] + 1}
            story = {'screen': 'skip', 'after': (corridor, 3 * self.WALK, room) if self.walk_to_portal else room}
            boss = ({'screen': 'battle'}, self.BATTLE, story)
            if self.gap_before_boss:
                self.show({'screen': None}, self.gap_before_boss, boss)
            else:
                self.show(walking, self.WALK, boss)
        elif idx in self.story_after:
            self.show({'screen': 'skip', 'after': self.junction()})
        else:
            self.show(walking, self.WALK, self.junction())

    def defeat_state(self):
        kind = self.losses.pop(0)
        return {'screen': 'defeat', 'free': kind == 'free', 'vanish': self.free_vanish}

    def tap_battle(self, x, y, st):
        if abs(x - 845) <= 20 and abs(y - 25) <= 20:
            if self.battle_auto:
                self.forbidden.append(('battle Auto tapped off', x, y))
            self.battle_auto = not self.battle_auto

    def tap_defeat(self, x, y, st):
        if inside((x, y), RETRY_BOX):
            self.show({'screen': 'retry_popup', 'free': bool(st.get('free')) and self.retry_popup_free,
                       'vanish': self.popup_free_vanish})
        elif inside((x, y), LEAVE_BOX):
            self.exiting = True
            self.show({'screen': None}, 1.0, {'screen': 'clear'})
        elif x >= LOBBY_X0 and y > 470 and x < 260:
            self.forbidden.append(('Lobby', x, y))

    def tap_retry_popup(self, x, y, st):
        if inside((x, y), RETRY_POP_CONFIRM_BOX) and st.get('free') and self.confirm_ignored:
            self.confirm_ignored -= 1
        elif inside((x, y), RETRY_POP_CONFIRM_BOX) and st.get('free'):
            self.exiting = True
            self.battle_auto = False
            if self.losses:
                nxt = self.defeat_state()
                if self.second_defeat_free:
                    nxt['free'] = True
                self.show({'screen': 'battle'}, self.BATTLE, nxt)
            else:
                back = {'screen': 'explore', 'compass': set(self.sets[1]), 'morale': 30}
                if self.fade:
                    self.show({'screen': 'defeat', 'free': True, 'fading': True}, 1.4, back)
                else:
                    self.show(back)
        elif inside((x, y), RETRY_POP_CANCEL_BOX):
            self.show({'screen': 'defeat', 'free': False})

    def tap_map(self, x, y, st):
        if abs(x - PIN[0]) <= 16 and abs(y - PIN[1]) <= 20:
            if not self.start_pin:
                self.forbidden.append(('tap on a hidden waypoint pin', x, y))
            self.show({'screen': 'popup', 'kind': 'waypoint', 'confirm': self.waypoint_confirm,
                       'confirm_left': self.confirm_frames})
        elif inside((x, y), MAP_CLOSE_BOX):
            self.show(self.junction())

    def tap_clear(self, x, y, st):
        self.show({'screen': 'mvp'})

    def tap_mvp(self, x, y, st):
        if inside((x, y), MVP_CONFIRM_BOX):
            self.show({'screen': None}, 1.0, {'screen': 'area_select'})


class FakeVision:
    def __init__(self, game):
        self.game = game
        self.scores = collections.defaultdict(lambda: (0.5, 1.0))
        self.topic_arrows = []

    @staticmethod
    def st(img):
        return img.state

    def screen(self, img):
        return img.state.get('screen')

    def popup(self, img):
        return img.state.get('kind') if img.state.get('screen') == 'popup' else None

    def is_connection_error(self, img):
        return img.state.get('screen') == 'connection'

    def compass(self, img):
        if img.state.get('screen') != 'explore' or (img.state.get('flicker') and img.state['n'] % 2):
            return {}
        return {d: laby.COMPASS[d] for d in img.state.get('compass', ())}

    def portal_label(self, img):
        at = img.state.get('portal') if img.state.get('screen') == 'explore' else None
        if at is not None:
            g = self.game
            g.label_reads += 1
            if g.label_reads <= g.label_drift or (g.wander and g.label_reads % 2):
                at = (at[0] + 16, at[1])
            elif g.label_bob and g.label_reads % 2:
                at = (at[0], at[1] + 16)
        return at

    def npc_bubble(self, img):
        at = img.state.get('bubble') if img.state.get('screen') == 'explore' else None
        if at is not None:
            g = self.game
            g.bubble_reads += 1
            if (g.bubble_jump and g.bubble_reads > 1) or (g.wander and g.bubble_reads % 2):
                at = (at[0] + 12, at[1])
        return at

    def npc_name(self, img):
        return None

    def morale(self, img):
        return img.state.get('morale')

    def topbar_ok(self, img):
        return img.state.get('screen') in ('explore', 'battle')

    def auto_icon(self, img):
        on = img.state.get('auto') and img.state.get('screen') == 'explore'
        return np.full((4, 4), float(img.state['n'] % 2) if on else 0.0, np.float32)

    def battle_auto_off_point(self, img):
        st = img.state
        looks_off = not st.get('battle_auto') or st.get('auto_icon_upright')
        if st.get('screen') != 'battle' or not looks_off:
            return None
        self.game.battle_auto_seen_off_at.append(self.game.clock.now)
        return 845, 25

    def start_pin(self, img):
        return PIN if img.state.get('screen') == 'map' and self.game.start_pin else None

    def waypoint_confirm(self, img):
        return bool(img.state.get('confirm')) and img.state.get('kind') == 'waypoint'

    def camp_bubbles(self, img):
        return []

    def camp_topic(self, img):
        return None

    def skip_point(self, img):
        return (915, 29) if img.state.get('screen') == 'skip' else None

    def skip_tutorial_point(self, img):
        return (871, 25) if img.state.get('screen') == 'tutorial' else None

    def tap_close_point(self, img):
        return (479, 430) if img.state.get('screen') == 'tap_close' else None

    def retry_free(self, img):
        return bool(img.state.get('free')) and img.state.get('screen') == 'defeat'

    def retry_pop_free(self, img):
        return bool(img.state.get('free')) and img.state.get('screen') == 'retry_popup'

    def leave_ok(self, img):
        return img.state.get('screen') == 'defeat'

    def labyrinth_id(self, img, screen):
        return 'tirel'

    def area_ok(self, img, screen):
        return True

    def labyrinth_title_key(self, img, screen):
        return np.zeros((2, 2), np.int16)

    area_key = labyrinth_title_key

    def team_power_key(self, img):
        return np.full((2, 2), img.state.get('team_power', 100), np.int16)


class FakeWindow:
    def __init__(self, game):
        self.game = game

    def alive(self):
        return True

    def minimized(self):
        return False

    def capture(self):
        return self.game.frame()

    def content_width(self):
        return 1280

    def cursor_on_game(self):
        return None

    def pointer_moves(self):
        pass

    def click(self, bx, by, hold=None, before_down=None):
        self.pointer_moves()
        if before_down:
            before_down()
        self.game.tap(bx, by)

    def release(self):
        pass

    def press(self, *a, **k):
        raise AssertionError('press (hold) is never used on the Tirel route')

    def drag(self, *a, **k):
        raise AssertionError('drag is never used on the Tirel route')

    def double_click(self, *a, **k):
        raise AssertionError('double click is never used on the Tirel route')


class PlayerTurnsAutoOnWindow(FakeWindow):
    def __init__(self, game, after):
        super().__init__(game)
        self.after, self.battle_seen, self.acted_at = after, None, None

    def player(self):
        now = self.game.clock.now
        if self.battle_seen is None and self.game.state.get('screen') == 'battle':
            self.battle_seen = now
        if self.battle_seen and self.acted_at is None and now - self.battle_seen >= self.after:
            self.acted_at = now
            self.game.battle_auto = True

    def capture(self):
        self.player()
        return super().capture()

    def cursor_on_game(self):
        self.player()
        reached = self.game.clock.now - self.battle_seen - self.after + 0.3 if self.battle_seen else -1.0
        return None if reached < 0 else (500 + int(min(reached, 0.3) * 1000), 30)


class PlayerTurnsAutoOffWindow(FakeWindow):
    def __init__(self, game, after):
        super().__init__(game)
        self.after, self.battle_seen, self.off_at, self.on_again_at = after, None, None, None

    def capture(self):
        now = self.game.clock.now
        if self.battle_seen is None and self.game.state.get('screen') == 'battle':
            self.battle_seen = now
        if self.battle_seen and self.off_at is None and now - self.battle_seen >= self.after:
            self.off_at = now
            self.game.battle_auto = False
        elif self.off_at and self.on_again_at is None and self.game.battle_auto:
            self.on_again_at = now
        return super().capture()


class MinimizedWindow(FakeWindow):
    def __init__(self, game, restorable=True, via_adb=False):
        super().__init__(game)
        self.restorable, self.via_adb, self.restores = restorable, via_adb, 0
        self.hidden = (game.clock.now + 5.0, game.clock.now + 35.0)

    def minimized(self):
        return self.hidden[0] <= self.game.clock.now < self.hidden[1]

    def capture(self):
        if self.minimized():
            raise AssertionError('captured while minimized')
        return super().capture()

    def restore_no_focus(self):
        self.restores += 1
        if self.restorable:
            self.hidden = (0.0, 0.0)


LINE = re.compile(r'\d\d:\d\d:\d\d\.\d{3} \[(INFO|BUY|WARN|ERROR|DONE|STEP|TRACE)\] (\S.*)')
run_numbers = itertools.count(1)


def file_lines(bot):
    """[(level, text)] of the log file."""
    with open(bot.logfile, encoding='utf-8') as f:
        return [LINE.fullmatch(line).groups() for line in f.read().splitlines()]


def run_bot(game, tap_offset=False, seed=7, window=None, make=None, vision=None, **settings):
    clock = game.clock
    logs = []
    cfg = laby.Settings(**{'tap_offset': tap_offset, 'camp': False, **settings})
    random.seed(seed)
    real_time, real_find = laby.time, laby.GameWindow.find
    laby.time = bot_base.time = run_waits.time = clock
    laby.GameWindow.find = lambda self: False
    try:
        bot = (make or laby.LabyrinthBot)(window or FakeWindow(game), cfg, on_log=lambda m, lvl: logs.append((lvl, m)),
                                          vision=vision or FakeVision(game))
        bot._stop = FakeEvent(clock)
        bot.logfile = os.path.join(laby.LOGS, f'run_test_{next(run_numbers)}.log')
        bot._run()
    finally:
        laby.time = bot_base.time = run_waits.time = real_time
        laby.GameWindow.find = real_find
    lines = file_lines(bot)
    assert not [text for _, text in lines if 'trace failed' in text], lines
    assert lines[-1][0] == 'TRACE' and lines[-1][1].startswith(f'end: result={bot.outcome} code='), lines[-1]
    return bot, [m.split(' ', 1)[1] for _, m in logs]


def logged(logs, key):
    return any(m.startswith(key) for m in logs)


class LoopTests(unittest.TestCase):
    def assert_clean(self, game):
        self.assertEqual(game.forbidden, [])

    def test_full_route_area_select_to_done(self):
        game = Game(Clock(), tutorial=True)
        bot, logs = run_bot(game)
        self.assertEqual(bot.outcome, 'done', bot.result)
        self.assertTrue(bot.result.startswith('done_exit'))
        self.assert_clean(game)
        self.assertTrue(bot.route.done)
        self.assertEqual(game.gi, len(routes.TIREL_AREA1))
        self.assertTrue(logged(logs, 'log_skip_tutorial'))
        self.assertTrue(logged(logs, 'log_talk_npc'))
        self.assertTrue(logged(logs, 'log_auto_on'))
        self.assertTrue(game.auto and game.battle_auto)
        steps = [m for m in logs if m.startswith('log_route_step')]
        self.assertEqual(len(steps), len(routes.TIREL_AREA1))
        self.assertIn('dir=N n=1 total=7', steps[0])
        self.assertTrue(logged(logs, 'log_portal'))

    def test_rotating_battle_auto_icon_is_never_tapped_off(self):
        for start in range(10):
            with self.subTest(start=start):
                game = Game(Clock(), entry=({'screen': 'battle'}, 400.0 + start * 0.05, {'screen': 'story_skip'}))
                game.battle_auto = True
                bot, _ = run_bot(game, seed=start)
                self.assertEqual(bot.outcome, 'done', bot.result)
                self.assert_clean(game)
                self.assertFalse([tp for tp in game.taps if tp[2] == 'battle'])

    def test_battle_auto_turned_on_by_the_player_is_not_tapped_off(self):
        for step in range(100):
            after = 1.0 + step * 0.02
            with self.subTest(after=after):
                game = Game(Clock(), entry=({'screen': 'battle'}, 40.0, {'screen': 'story_skip'}))
                bot, _ = run_bot(game, seed=step, window=PlayerTurnsAutoOnWindow(game, after))
                self.assertEqual(bot.outcome, 'done', bot.result)
                self.assert_clean(game)

    def test_battle_auto_turned_off_by_the_player_comes_back_within_15_seconds(self):
        waits = []
        for step in range(20):
            game = Game(Clock(), entry=({'screen': 'battle'}, 40.0, {'screen': 'story_skip'}))
            game.battle_auto = True
            window = PlayerTurnsAutoOffWindow(game, 5.0 + step * 0.5)
            bot, _ = run_bot(game, seed=step, window=window)
            self.assertEqual(bot.outcome, 'done', bot.result)
            self.assert_clean(game)
            waits.append(window.on_again_at - window.off_at)
            seen_first, seen_again = game.battle_auto_seen_off_at[:2]
            self.assertGreaterEqual(seen_again - seen_first, 1.2)
        self.assertLess(max(waits), 15.0)
        self.assertGreater(max(waits), 9.0)

    def test_slow_captures_do_not_keep_step_with_the_turning_battle_auto_icon(self):
        def looks_off_all_along(seed, capture_secs):
            clock = Clock()
            bot = laby.LabyrinthBot.__new__(laby.LabyrinthBot)
            bot._stop = FakeEvent(clock)
            bot.vision = SimpleNamespace(battle_auto_off_point=lambda off: (845, 25) if off else None)
            first_look = seed % 12 * 0.01 - capture_secs

            def grab():
                clock.sleep(capture_secs)
                return (clock.now - clock.start + first_look) % 0.69 < 0.12

            bot.grab = grab
            random.seed(seed)
            with mock.patch.object(laby, 'time', clock):
                return bot.battle_auto_stays_off()

        self.assertEqual(sum(looks_off_all_along(seed, 0.01) for seed in range(300)), 0)
        self.assertLess(sum(looks_off_all_along(seed, 0.6) for seed in range(300)), 15)

    def test_slow_captures_do_not_keep_step_with_the_turning_auto_icon(self):
        """The turning icon looks the same again every half turn; seen as off, the tap turns Auto off."""
        def answer(seed, capture_secs, half_turn):
            clock = Clock()
            bot = laby.LabyrinthBot.__new__(laby.LabyrinthBot)
            bot._stop, bot.trace_new = FakeEvent(clock), lambda *_: None
            bot.vision = SimpleNamespace(auto_icon=lambda icon: icon)

            def grab():
                clock.sleep(capture_secs * (1 + seed % 7 * 0.03))
                turn = (clock.now - clock.start + seed * 0.013) / half_turn * 2 * np.pi if half_turn else 0
                return 0.11 * np.array([np.cos(turn), np.sin(turn)], np.float32)

            bot.grab = grab
            random.seed(seed)
            return bot.auto_spinning(lambda img: True)

        for capture_secs in (0.01, 0.1, 0.2, 0.35, 0.6):
            for half_turn in (0.45, 0.5, 0.55):
                with self.subTest(capture_secs=capture_secs, half_turn=half_turn):
                    answers = [answer(seed, capture_secs, half_turn) for seed in range(100)]
                    self.assertNotIn(False, answers)
                    self.assertGreater(answers.count(True), 90)
            self.assertIs(answer(0, capture_secs, None), False)

    def test_final_morale_is_the_one_shown_in_the_portal_room(self):
        game = Game(Clock(), walk_to_portal=True)
        bot, logs = run_bot(game)
        self.assertEqual(bot.outcome, 'done', bot.result)
        self.assert_clean(game)
        self.assertTrue(logged(logs, 'log_morale morale=31'))
        self.assertIn('morale=30', bot.result)

    def test_minimized_game_is_restored_only_when_the_option_is_on(self):
        def restore_emulator(win, on_restored):
            win.restore_no_focus()
            on_restored()
        for name, auto_restore, window, restores, restored, waited in (
            ('off', False, {}, 0, False, True),
            ('Steam', True, {}, 1, True, False),
            ('emulator', True, {'via_adb': True}, 1, True, False),
            ('restore fails', True, {'restorable': False}, 1, False, True),
        ):
            with self.subTest(name), mock.patch.object(laby, 'restore_emulator', restore_emulator):
                game = Game(Clock())
                win = MinimizedWindow(game, **window)
                bot, logs = run_bot(game, window=win, auto_restore=auto_restore)
                self.assertEqual(bot.outcome, 'done', bot.result)
                self.assert_clean(game)
                self.assertEqual((win.restores, logged(logs, 'log_auto_restored'), logged(logs, 'log_wait_minimized')),
                                 (restores, restored, waited))

    def test_auto_assign_waits_and_never_taps(self):
        game = Game(Clock(), assign=True)
        bot, logs = run_bot(game)
        self.assertEqual(bot.outcome, 'done', bot.result)
        self.assert_clean(game)
        self.assertTrue(logged(logs, 'log_set_team'))
        self.assertFalse([tp for tp in game.taps if tp[2] == 'auto_assign'])
        self.assertEqual(sum(1 for tp in game.taps if tp[2] == 'team'), 2)

    def test_unknown_skip_tutorial_confirm_stops(self):
        for after in ('other', None):
            with self.subTest(after=after):
                game = Game(Clock(), tutorial=True, after_skip_tutorial=after)
                bot, logs = run_bot(game)
                self.assertEqual(bot.outcome, 'failed')
                self.assertTrue(bot.result.startswith('err_unknown_popup'), bot.result)
                self.assert_clean(game)

    def test_start_inside_the_maze_is_refused(self):
        game = Game(Clock(), start='explore')
        bot, _ = run_bot(game)
        self.assertEqual(bot.outcome, 'failed')
        self.assertTrue(bot.result.startswith('err_not_ready'), bot.result)
        self.assertEqual(game.taps, [])

    def test_story_after_a_direction_tap_still_advances(self):
        game = Game(Clock(), story_after={0, 3})
        bot, _ = run_bot(game)
        self.assertEqual(bot.outcome, 'done', bot.result)
        self.assert_clean(game)

    def test_unreadable_frames_before_the_boss_battle(self):
        game = Game(Clock(), gap_before_boss=3.0)
        bot, _ = run_bot(game)
        self.assertEqual(bot.outcome, 'done', bot.result)
        self.assert_clean(game)

    def test_unexpected_compass_stops_without_tapping_it(self):
        game = Game(Clock(), sets=[{'N', 'E'}])
        bot, _ = run_bot(game)
        self.assertEqual(bot.outcome, 'failed')
        self.assertTrue(bot.result.startswith('err_route_unexpected dirs=NE'), bot.result)
        self.assertFalse([tp for tp in game.taps if any(abs(tp[0] - cx) <= 22 and abs(tp[1] - cy) <= 22
                                                       for cx, cy in laby.COMPASS.values())])

    def test_talk_gives_up_after_the_last_try_and_goes_on(self):
        game = Game(Clock(), bubble_stays=True)
        bot, logs = run_bot(game)
        self.assertEqual(bot.outcome, 'done', bot.result)
        self.assertEqual(len([m for m in logs if m.startswith('log_talk_npc')]), 1)
        self.assertTrue(logged(logs, 'log_npc_no_new_talk'))

    def test_no_bubble_goes_straight_on(self):
        game = Game(Clock(), aither_bubble=False)
        bot, logs = run_bot(game)
        self.assertEqual(bot.outcome, 'done', bot.result)
        self.assertFalse(logged(logs, 'log_talk_npc'))

    def test_first_loss_free_retry_then_leave_through_portal(self):
        game = Game(Clock(), losses=['free'])
        bot, logs = run_bot(game)
        self.assertEqual(bot.outcome, 'stopped', bot.result)
        self.assertTrue(bot.result.startswith('done_lost_left'))
        self.assert_clean(game)
        self.assertTrue(logged(logs, 'log_retry'))
        self.assertTrue(logged(logs, 'log_open_map'))
        self.assertTrue(logged(logs, 'log_waypoint'))
        self.assertTrue(logged(logs, 'log_portal'))
        self.assertEqual(bot.morale, 27)
        confirms = [tp for tp in game.taps if tp[2] == 'retry_popup' and inside(tp[:2], RETRY_POP_CONFIRM_BOX)]
        self.assertEqual(len(confirms), 1)
        self.assertTrue(confirms[0][3]['free'])
        self.assertEqual([tp[:2] for tp in game.taps if tp[2] == 'map'], [PIN])
        waypoint = [tp for tp in game.taps if tp[3].get('kind') == 'waypoint']
        self.assertEqual(len(waypoint), 1)
        self.assertTrue(inside(waypoint[0][:2], POPUP_CONFIRM_BOX))
        screens = [tp[2] if tp[2] != 'popup' else tp[3]['kind'] for tp in game.taps]
        tail = screens[screens.index('map'):]
        self.assertEqual([s for i, s in enumerate(tail) if i == 0 or s != tail[i - 1]],
                         ['map', 'waypoint', 'explore', 'portal', 'clear', 'mvp'])

    def test_no_start_pin_stops_without_tapping_the_map(self):
        game = Game(Clock(), losses=['free'], start_pin=False)
        bot, logs = run_bot(game)
        self.assertEqual(bot.outcome, 'failed')
        self.assertTrue(bot.result.startswith('err_no_exit'), bot.result)
        self.assert_clean(game)
        self.assertTrue(logged(logs, 'log_open_map'))
        self.assertFalse([tp for tp in game.taps if tp[2] == 'map'])

    def test_waypoint_popup_without_confirm_text_is_never_confirmed(self):
        game = Game(Clock(), losses=['free'], waypoint_confirm=False)
        bot, logs = run_bot(game)
        self.assertEqual(bot.outcome, 'failed')
        self.assertTrue(bot.result.startswith('err_no_exit'), bot.result)
        self.assert_clean(game)
        waypoint = [tp for tp in game.taps if tp[3].get('kind') == 'waypoint']
        self.assertTrue(waypoint)
        self.assertTrue(all(inside(tp[:2], POPUP_CANCEL_BOX) for tp in waypoint))
        self.assertFalse(logged(logs, 'log_waypoint'))

    def test_second_loss_paid_taps_leave_only(self):
        for offset in (False, True):
            with self.subTest(tap_offset=offset):
                game = Game(Clock(), losses=['free', 'paid'])
                bot, logs = run_bot(game, tap_offset=offset)
                self.assertEqual(bot.outcome, 'failed', bot.result)
                self.assertTrue(bot.result.startswith('done_lost_twice'))
                self.assert_clean(game)
                defeat_taps = [tp for tp in game.taps if tp[2] == 'defeat']
                paid = [tp for tp in defeat_taps if not tp[3].get('free')]
                self.assertTrue(paid)
                for x, y, _, _ in paid:
                    self.assertTrue(inside((x, y), LEAVE_BOX), (x, y))
                    self.assertFalse(inside((x, y), laby.RETRY_BOX[0]))
                self.assertTrue(logged(logs, 'log_leave_paid'))
                self.assertFalse(logged(logs, 'log_leave_no_free_retry'))

    def test_no_tap_in_paid_retry_box_with_random_offsets(self):
        for seed in range(5):
            game = Game(Clock(), losses=['paid'])
            bot, logs = run_bot(game, tap_offset=True, seed=seed)
            self.assertEqual(bot.outcome, 'failed', bot.result)
            self.assertTrue(bot.result.startswith('done_lost_no_free_retry'), bot.result)
            self.assertTrue(logged(logs, 'log_leave_no_free_retry'))
            self.assertFalse(logged(logs, 'log_leave_paid'))
            self.assert_clean(game)
            self.assertFalse([tp for tp in game.taps if tp[2] == 'defeat' and inside(tp[:2], RETRY_BOX)])

    def test_after_retry_free_again_still_leaves(self):
        game = Game(Clock(), losses=['free', 'free'], second_defeat_free=True)
        bot, _ = run_bot(game)
        self.assertEqual(bot.outcome, 'failed', bot.result)
        self.assertTrue(bot.result.startswith('done_lost_twice'))
        retry_taps = [tp for tp in game.taps if tp[2] == 'defeat' and inside(tp[:2], RETRY_BOX)]
        self.assertEqual(len(retry_taps), 1)

    def test_free_vanishing_before_the_tap_is_not_retried(self):
        game = Game(Clock(), losses=['free'], free_vanish=True)
        bot, _ = run_bot(game)
        self.assert_clean(game)
        self.assertFalse([tp for tp in game.taps if tp[2] == 'defeat' and inside(tp[:2], RETRY_BOX)])
        self.assertEqual(bot.outcome, 'failed', bot.result)
        self.assertTrue(bot.result.startswith('done_lost_no_free_retry'), bot.result)

    def test_retry_popup_without_free_cancels_and_stops(self):
        game = Game(Clock(), losses=['free'], retry_popup_free=False)
        bot, _ = run_bot(game)
        self.assertEqual(bot.outcome, 'failed')
        self.assertTrue(bot.result.startswith('err_retry_not_free'))
        self.assert_clean(game)
        self.assertTrue([tp for tp in game.taps if tp[2] == 'retry_popup' and inside(tp[:2], RETRY_POP_CANCEL_BOX)])

    def test_unknown_popup_in_the_maze_stops(self):
        junction = {'screen': 'explore', 'compass': {'N', 'W'}, 'morale': 40}
        game = Game(Clock(), entry=(junction, 2.0, {'screen': 'popup', 'kind': 'other'}))
        bot, _ = run_bot(game)
        self.assertEqual(bot.outcome, 'failed')
        self.assertTrue(bot.result.startswith('err_unknown_popup'), bot.result)
        self.assert_clean(game)

    def test_animated_unknown_screen_after_a_battle_stops(self):
        game = Game(Clock(), entry=({'screen': 'battle'}, 3.0, {'screen': None, 'animate': True}))
        bot, _ = run_bot(game)
        self.assertEqual(bot.outcome, 'failed')
        self.assertTrue(bot.result.startswith('err_battle_timeout'), bot.result)
        self.assert_clean(game)

    def test_direction_buttons_that_never_settle_stop(self):
        game = Game(Clock(), entry={'screen': 'explore', 'compass': {'N', 'E'}, 'flicker': True, 'morale': 40})
        bot, _ = run_bot(game)
        self.assertEqual(bot.outcome, 'failed')
        self.assertTrue(bot.result.startswith('err_junction_unsettled'), bot.result)
        self.assertFalse([tp for tp in game.taps if any(abs(tp[0] - cx) <= 22 and abs(tp[1] - cy) <= 22
                                                       for cx, cy in laby.COMPASS.values())])
        self.assert_clean(game)

    def test_camp_scene_with_no_one_to_talk_to_stops(self):
        game = Game(Clock(), entry=({'screen': 'battle'}, 3.0, {'screen': 'camp_scene'}))
        bot, _ = run_bot(game)
        self.assertEqual(bot.outcome, 'failed')
        self.assertTrue(bot.result.startswith('err_camp_no_talk'), bot.result)
        self.assert_clean(game)
        self.assertFalse([tp for tp in game.taps if tp[2] == 'popup'])

    def test_retry_confirm_missed_once_is_tapped_again_while_free(self):
        game = Game(Clock(), losses=['free'], confirm_ignored=1)
        bot, _ = run_bot(game)
        self.assertEqual(bot.outcome, 'stopped', bot.result)
        self.assertTrue(bot.result.startswith('done_lost_left'))
        self.assert_clean(game)
        confirms = [tp for tp in game.taps if tp[2] == 'retry_popup' and inside(tp[:2], RETRY_POP_CONFIRM_BOX)]
        self.assertEqual(len(confirms), 2)
        self.assertTrue(all(tp[3]['free'] for tp in confirms))

    def test_free_vanishing_on_the_retry_popup_cancels(self):
        game = Game(Clock(), losses=['free'], popup_free_vanish=True)
        bot, _ = run_bot(game)
        self.assertEqual(bot.outcome, 'failed')
        self.assertTrue(bot.result.startswith('err_retry_not_free'), bot.result)
        self.assert_clean(game)
        self.assertFalse([tp for tp in game.taps if tp[2] == 'retry_popup' and inside(tp[:2], RETRY_POP_CONFIRM_BOX)])

    def test_fading_screens_after_confirm_are_not_tapped(self):
        game = Game(Clock(), losses=['free'], fade=True)
        bot, logs = run_bot(game)
        self.assertEqual(bot.outcome, 'stopped', bot.result)
        self.assertTrue(bot.result.startswith('done_lost_left'), bot.result)
        self.assert_clean(game)
        self.assertFalse(bot.leaving)
        self.assertFalse(logged(logs, 'log_leave_paid') or logged(logs, 'log_leave_no_free_retry'))
        self.assertFalse(logged(logs, 'log_popup_cancel'))
        self.assertTrue(logged(logs, 'log_waypoint'))

    def test_confirm_vanishing_before_the_tap_is_never_confirmed(self):
        game = Game(Clock(), losses=['free'], confirm_frames=2)
        bot, logs = run_bot(game)
        self.assertEqual(bot.outcome, 'failed')
        self.assertTrue(bot.result.startswith('err_no_exit'), bot.result)
        self.assert_clean(game)
        waypoint = [tp for tp in game.taps if tp[3].get('kind') == 'waypoint']
        self.assertTrue(waypoint)
        self.assertTrue(all(inside(tp[:2], POPUP_CANCEL_BOX) for tp in waypoint))
        self.assertFalse(logged(logs, 'log_waypoint'))
        self.assertEqual(len([m for m in logs if m.startswith('log_popup_cancel')]), len(waypoint))

    def count_skips(self):
        real = laby.LabyrinthBot.skipped_tap
        skips = []

        def counted(bot, what):
            skips.append(what)
            return real(bot, what)

        laby.LabyrinthBot.skipped_tap = counted
        self.addCleanup(setattr, laby.LabyrinthBot, 'skipped_tap', real)
        return skips

    def test_bubble_moving_before_the_tap_uses_no_try(self):
        skips = self.count_skips()
        game = Game(Clock(), bubble_jump=True)
        bot, logs = run_bot(game)
        self.assertEqual(skips, ['Aither'])
        self.assertEqual(bot.outcome, 'done', bot.result)
        self.assert_clean(game)
        self.assertEqual(len([m for m in logs if m.startswith('log_talk_npc')]), 1)
        self.assertEqual(bot.route.talk_tries, 0)
        self.assertFalse(logged(logs, 'log_npc_no_new_talk'))

    def test_portal_label_bobbing_is_tapped_without_a_skip(self):
        skips = self.count_skips()
        game = Game(Clock(), label_bob=True)
        bot, logs = run_bot(game)
        self.assertEqual(skips, [])
        self.assertEqual(bot.outcome, 'done', bot.result)
        self.assert_clean(game)
        self.assertEqual(len([tp for tp in game.taps if tp[2] == 'explore' and tp[3].get('portal')]), 1)

    def test_portal_label_drifting_before_the_tap_is_not_counted(self):
        skips = self.count_skips()
        game = Game(Clock(), label_drift=2)
        bot, logs = run_bot(game)
        self.assertEqual(skips, ['Clear Portal'])
        self.assertEqual(bot.outcome, 'done', bot.result)
        self.assert_clean(game)
        self.assertEqual(len([m for m in logs if m.startswith('log_object')]), 1)
        self.assertEqual(len([tp for tp in game.taps if tp[2] == 'explore' and tp[3].get('portal')]), 1)

    def test_targets_that_never_settle_are_bounded(self):
        game = Game(Clock(), wander=True)
        bot, logs = run_bot(game)
        self.assertEqual(bot.outcome, 'failed')
        self.assertTrue(bot.result.startswith('err_target_moving'), bot.result)
        self.assert_clean(game)
        self.assertFalse(logged(logs, 'log_talk_npc'))
        self.assertFalse(logged(logs, 'log_npc_no_new_talk'))
        self.assertEqual(game.gi, len(routes.TIREL_AREA1))
        self.assertFalse(logged(logs, 'log_object'))
        on_compass = lambda tp: any(abs(tp[0] - cx) <= 22 and abs(tp[1] - cy) <= 22 for cx, cy in laby.COMPASS.values())
        self.assertFalse([tp for tp in game.taps if tp[2] == 'explore' and not on_compass(tp)
                          and (tp[3].get('portal') or tp[3].get('bubble'))])

    def test_back_on_the_team_screen_stops_without_start(self):
        game = Game(Clock())
        lost = {'n': 0}
        walk = game.walk

        def thrown_out(d, st):
            lost['n'] += 1
            walk(d, st) if lost['n'] < 3 else game.show({'screen': 'team'})
        game.walk = thrown_out
        bot, _ = run_bot(game)
        self.assertEqual(bot.outcome, 'failed')
        self.assertTrue(bot.result.startswith('err_team_again'), bot.result)
        self.assertEqual(sum(tap[2] == 'team' for tap in game.taps), 1)

    def test_a_new_entry_starts_from_the_same_state_as_the_first(self):
        bot = laby.LabyrinthBot(FakeWindow(Game(Clock())), laby.Settings(), vision=FakeVision(None))
        fresh = dict(vars(bot))
        set_by = set(re.findall(r'self\.(\w+)(?=[,\s\w.]*=[^=])', inspect.getsource(laby.LabyrinthBot.reset_entry)))
        self.assertIn('retried', set_by)
        for name in set_by:
            setattr(bot, name, 'used')
        bot.reset_entry()
        self.assertEqual({name: getattr(bot, name) for name in set_by}, {name: fresh[name] for name in set_by})
        changing = {'battles', 'losses', 'morale', 'steps', 'stand', 'in_battle', 'battle_started', 'battle_auto_at',
                    'battle_auto_streak', 'battle_auto_taps', 'watching', 'disconnected', 'loss', 'message_since'}
        whole_run = {name for name in fresh if name not in set_by} - changing
        self.assertEqual(whole_run, {'win', 'cfg', 'vision', 'on_log', 'on_update', '_on_activity', '_on_crash', '_activity_next',
                                     '_stop', 'thread', 'route', 'result', 'outcome', '_pause', 'started', '_still_wake_at',
                                     '_diag_buf', 'run_id', 'logfile'}, 'a new field: for one entry (reset_entry) or the run?')

    def test_settings_are_forced_to_tirel_follow_guide(self):
        cfg = laby.Settings(labyrinth_id='great_farche', follow_guide=False)
        self.assertEqual((cfg.labyrinth_id, cfg.follow_guide), ('tirel', True))
        cfg.save()
        with open(laby.SETTINGS, 'w', encoding='utf-8') as f:
            f.write('{"labyrinth_id": "nixied", "follow_guide": false, "camp_morale": -20}')
        loaded = laby.Settings.load()
        self.assertEqual((loaded.labyrinth_id, loaded.follow_guide, loaded.camp_morale), ('tirel', True, -20))


class EmuWindowTests(unittest.TestCase):
    def make(self, raw):
        win = laby.EmuWindow.__new__(laby.EmuWindow)
        win.size = (raw.shape[1], raw.shape[0])
        win.capture_raw = lambda: raw
        return win

    def test_capture_goes_through_to_base(self):
        raw = np.full((1080, 2400, 3), 90, np.uint8)
        win = self.make(raw)
        img = win.capture()
        self.assertEqual(img.shape, (540, 1200, 3))
        self.assertEqual(win.frame_width, 1920)
        self.assertEqual(win._to_device(*laby.point(img, laby.LEAVE)), (round((85 + 8) * 2), 992))

    def test_stop_is_tested_before_the_touch(self):
        win = self.make(np.full((540, 960, 3), 90, np.uint8))
        sent = []
        win.touch_tried = True
        win.touch = SimpleNamespace(tap=lambda _x, _y, _hold, before_down: (before_down(), sent.append('touch')))
        win.click(10, 20, before_down=lambda: sent.append('check'))
        self.assertEqual(sent, ['check', 'touch'])
        with self.assertRaises(laby.StopRequested):
            win.click(10, 20, before_down=mock.Mock(side_effect=laby.StopRequested))
        self.assertEqual(sent, ['check', 'touch'])

    def test_hold_double_click_fail_closed(self):
        win = self.make(np.full((540, 960, 3), 90, np.uint8))
        win.release()
        for call in (lambda: win.press(10, 10), lambda: win.double_click(5, 5)):
            with self.assertRaises(laby.BotError) as e:
                call()
            self.assertTrue(str(e.exception).startswith('err_emu_unsupported'))

    def test_a_drag_is_sent_once(self):
        """`input swipe` only when the touch service sent nothing; any other error may have moved the map already."""
        for error, expected in ((None, ['check', 'touch']), (laby.TouchNotSent('x'), ['check', 'touch', 'dropped', 'check', 'input']),
                                (OSError('x'), ['check', 'touch', 'dropped'])):
            win, sent = self.make(np.full((1080, 1920, 3), 90, np.uint8)), []
            win.touch_tried, win.serial = True, 'x'

            def swipe(*at):
                self.assertEqual(at, (200, 400, 400, 600, laby.DRAG_MS))
                sent.append('touch')
                if error:
                    raise error
            win.touch = SimpleNamespace(swipe=swipe)
            win._drop_touch = lambda reason: sent.append('dropped')
            win._input = lambda command, before_send: (before_send(), sent.append('input'))
            win.drag(100, 200, 200, 300, before_down=lambda: sent.append('check'))
            self.assertEqual(sent, expected)
            with self.assertRaises(laby.StopRequested):
                win.drag(100, 200, 200, 300, before_down=mock.Mock(side_effect=laby.StopRequested))
            self.assertEqual(sent, expected)


AL_CALIB = TOOL / 'calib' / 'epic_seven_1.0.1057'
GC_CALIB = TOOL.parent / 'calib' / 'game_common' / 'epic_seven_1.0.1057'
SIZES = ('960x540', '1280x720', '1440x810', '1600x900', '1920x1080', '1440x1080', '1512x1080', '1620x1080',
         '1726x1080', '1728x1080', '1800x1080', '2160x1080', '2340x1080', '2400x1080', '2520x1080')
AL, GC = 'al', 'gc'
CROPS = {name: (GC if os.path.isabs(src) else AL, os.path.basename(src)[:-len('_960x540.png')], box)
         for name, (src, box) in build_assets.CROPS.items()}
SCREENS = {
    (AL, 'area_select_tirel'): 'area_select', (AL, 'area_select_tirel_area2_unlocked'): 'area_select',
    (AL, 'team_setup_tirel'): 'team', (AL, 'popup_auto_assign'): 'auto_assign',
    (GC, 'skip_tutorial_labyrinth_clear_portal'): 'tutorial', (GC, 'skip_tutorial_labyrinth_large_map'): 'tutorial',
    (GC, 'skip_tutorial_battle_auto_speed'): 'tutorial', (GC, 'skip_tutorial_ready_supporter_auto'): 'tutorial',
    (AL, 'junction_nesw_npc_tirel'): 'explore', (AL, 'junction_nw_npc_tutorial_tirel'): 'explore',
    (AL, 'junction_new_hall_corner_tirel'): 'explore', (AL, 'deadend_s_npc_aither_tirel'): 'explore',
    (AL, 'deadend_e_chest_open_tirel'): 'explore',
    (AL, 'popup_camping_tirel'): 'popup', (AL, 'popup_clear_portal_tirel'): 'popup',
    (AL, 'popup_retry_free'): 'retry_popup', (AL, 'failed_retry_free'): 'defeat', (AL, 'failed_retry_paid'): 'defeat',
    (AL, 'map_tirel_area1_start'): 'map', (AL, 'map_junction_nw_tirel'): 'map', (AL, 'map_tirel_area1_waypoints'): 'map',
    (AL, 'popup_waypoint_portal_tirel'): 'popup',
    (AL, 'camp_heroes_conv2_tirel'): 'camp_scene', (AL, 'camp_choose_topic_tirel'): 'camp_topic',
    (AL, 'camp_choose_topic_no3up_tirel'): 'camp_topic', (AL, 'camp_topic_dialogue_tirel'): 'camp_dialog',
    (AL, 'camp_result_morale_tirel'): 'tap_close', (AL, 'clear_tirel'): 'clear',
    (AL, 'mvp_result_tirel'): 'mvp', (AL, 'story_clear_portal_tirel'): 'skip',
    (GC, 'battle_auto_off'): 'battle', (GC, 'battle_auto_on'): ('battle', None), (GC, 'battle_auto_locked'): 'battle',
    (GC, 'battle_auto_off_try_again'): None,
    (GC, 'skip_popup_story'): 'story_skip', (GC, 'story_dialog_skip'): 'skip',
}
COMPASS_SETS = {
    (AL, 'junction_nesw_npc_tirel'): 'NEWS', (AL, 'junction_nw_npc_tutorial_tirel'): 'NW',
    (AL, 'deadend_s_npc_aither_tirel'): 'S', (AL, 'deadend_e_chest_open_tirel'): 'E',
    (AL, 'junction_new_hall_corner_tirel'): 'NEW', (GC, 'skip_tutorial_labyrinth_clear_portal'): 'NS',
    (AL, 'popup_camping_tirel'): '-',
    (AL, 'map_junction_nw_tirel'): '-',
}


def frame_path(src, stem, size):
    return (AL_CALIB if src == AL else GC_CALIB) / f'{stem}_{size}.png'


def have_frames():
    return all(frame_path(src, stem, '960x540').exists() for src, stem, _ in CROPS.values())


@unittest.skipUnless(have_frames(), 'calib frames (auto-labyrinth/calib, arkysuite/calib/game_common) missing')
class FrameLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        templates = {}
        for name, (src, stem, (x0, y0, x1, y1)) in CROPS.items():
            templates[name] = load_frame(str(frame_path(src, stem, '960x540')))[y0:y1, x0:x1].copy()
        cls.v = laby.Vision(templates=templates)
        cls.cache = {}

    def frames(self, src, stem):
        for size in SIZES:
            path = frame_path(src, stem, size)
            if path.exists():
                key = (src, stem, size)
                if key not in self.cache:
                    self.cache[key] = load_frame(str(path))
                yield size, self.cache[key]

    def test_screens_at_all_sizes(self):
        for (src, stem), want in SCREENS.items():
            for size, img in self.frames(src, stem):
                with self.subTest(frame=stem, size=size):
                    self.assertIn(self.v.screen(img), want if isinstance(want, tuple) else (want,))

    def test_popup_kinds(self):
        for stem, want in (('popup_camping_tirel', 'camping'), ('popup_clear_portal_tirel', 'portal'),
                           ('popup_waypoint_portal_tirel', 'waypoint')):
            for size, img in self.frames(AL, stem):
                with self.subTest(frame=stem, size=size):
                    self.assertEqual(self.v.popup(img), want)

    def test_waypoint_confirm_only_on_the_waypoint_popup(self):
        for stem, want in (('popup_waypoint_portal_tirel', True), ('popup_clear_portal_tirel', False)):
            for size, img in self.frames(AL, stem):
                with self.subTest(frame=stem, size=size):
                    self.assertEqual(self.v.waypoint_confirm(img), want)

    def test_compass_sets(self):
        for (src, stem), want in COMPASS_SETS.items():
            for size, img in self.frames(src, stem):
                with self.subTest(frame=stem, size=size):
                    self.assertEqual(routes.dirs_text(self.v.compass(img)), want)

    def test_compass_centres_follow_the_centre_anchor(self):
        for size, img in self.frames(AL, 'junction_nesw_npc_tirel'):
            dx = layout(img)[1]
            for d, (x, y) in self.v.compass(img).items():
                cx, cy = laby.COMPASS[d]
                self.assertLessEqual(abs(x - cx - dx), 3, (size, d))
                self.assertLessEqual(abs(y - cy), 3, (size, d))

    def test_retry_free_and_paid(self):
        for stem, free in (('failed_retry_free', True), ('failed_retry_paid', False)):
            for size, img in self.frames(AL, stem):
                with self.subTest(frame=stem, size=size):
                    self.assertEqual(self.v.retry_free(img), free)
                    self.assertTrue(self.v.leave_ok(img))
        for size, img in self.frames(AL, 'popup_retry_free'):
            with self.subTest(size=size):
                self.assertTrue(self.v.retry_pop_free(img))
                paid = img.copy()
                x0, y0, x1, y1 = laby.region(img, laby.RETRY_POP_FREE_REGION)
                paid[y0 + 9:y1 - 8, x0 + 18:x1 - 19] = paid[y0 + 9:y1 - 8, x0 + 18:x0 + 19]
                self.assertFalse(self.v.retry_pop_free(paid))

    def test_leave_point_stays_inside_leave_and_far_from_retry(self):
        lx, ly = laby.LEAVE[0]
        sx, sy = laby.LEAVE_SPREAD
        bx0, by0, bx1, by1 = LEAVE_BOX
        for stem in ('failed_retry_free', 'failed_retry_paid'):
            for size, img in self.frames(AL, stem):
                with self.subTest(frame=stem, size=size):
                    _, _, (cx, cy) = self.v._mark(img, 'leave_btn', laby.LEAVE_REGION)
                    t0x, t0y, t1x, t1y = CROPS['leave_btn'][2]
                    ox, oy = cx - (t0x + t1x) // 2, cy - (t0y + t1y) // 2
                    box = (bx0 + ox, by0 + oy, bx1 + ox, by1 + oy)
                    px, py = laby.point(img, laby.LEAVE)
                    for corner in ((px - sx, py - sy), (px + sx, py + sy), (px - sx, py + sy), (px + sx, py - sy)):
                        self.assertTrue(inside(corner, box), (corner, box))
                        self.assertLess(corner[0], LOBBY_X0 + ox)
                        self.assertFalse(inside(corner, laby.region(img, laby.RETRY_BOX)))

    def test_tap_points_inside_their_buttons(self):
        cases = (
            ('area_select_tirel', 'area_select_team', laby.SELECT_TEAM, laby.TAP_OFFSET, SELECT_TEAM_BOX),
            ('team_setup_tirel', 'team_start', laby.TEAM_START, laby.TAP_OFFSET, START_BOX),
            ('failed_retry_free', 'retry_btn', laby.RETRY, laby.RETRY_SPREAD, RETRY_BOX),
            ('popup_retry_free', 'retry_pop_free', laby.RETRY_POP_CONFIRM, laby.RETRY_POP_CONFIRM_SPREAD,
             RETRY_POP_CONFIRM_BOX),
            ('popup_retry_free', 'retry_pop_cancel', laby.RETRY_POP_CANCEL, laby.RETRY_POP_CANCEL_SPREAD,
             RETRY_POP_CANCEL_BOX),
            ('popup_clear_portal_tirel', 'pop_cancel', laby.POPUP_CANCEL, laby.TAP_OFFSET, POPUP_CANCEL_BOX),
            ('popup_clear_portal_tirel', 'pop_cancel', laby.POPUP_CONFIRM, laby.TAP_OFFSET, POPUP_CONFIRM_BOX),
            ('popup_waypoint_portal_tirel', 'pop_confirm', laby.POPUP_CONFIRM, laby.TAP_OFFSET, POPUP_CONFIRM_BOX),
            ('mvp_result_tirel', 'mvp_results', laby.MVP_CONFIRM, (40, 10), MVP_CONFIRM_BOX),
            ('map_tirel_area1_start', 'map_close', laby.MAP_CLOSE, laby.TAP_OFFSET, MAP_CLOSE_BOX),
            ('junction_nesw_npc_tirel', 'topbar', laby.AUTO_BTN, (3, 3), AUTO_BOX),
            ('junction_nesw_npc_tirel', 'hud_potion', laby.MINIMAP_TAP, (6, 6), MINIMAP_BOX),
            ('junction_nesw_npc_tirel', 'hud_potion', laby.TENT, (8, 8), (92, 482, 138, 528)),
        )
        regions = {'area_select_team': laby.SELECT_TEAM_REGION, 'team_start': laby.TEAM_START_REGION,
                   'retry_btn': laby.RETRY_REGION, 'retry_pop_free': laby.RETRY_POP_FREE_REGION,
                   'retry_pop_cancel': laby.RETRY_POP_CANCEL_REGION, 'pop_cancel': laby.POPUP_CANCEL_REGION,
                   'pop_confirm': laby.POP_CONFIRM_REGION,
                   'mvp_results': laby.MVP_RESULTS_REGION, 'map_close': laby.MAP_CLOSE_REGION,
                   'topbar': laby.TOPBAR_REGION, 'hud_potion': laby.HUD_POTION_REGION}
        for stem, tmpl, spec, (sx, sy), (bx0, by0, bx1, by1) in cases:
            src = AL
            for size, img in self.frames(src, stem):
                with self.subTest(frame=stem, tap=spec, size=size):
                    score, _, (cx, cy) = self.v._mark(img, tmpl, regions[tmpl])
                    self.assertGreaterEqual(score, 0.8)
                    t0x, t0y, t1x, t1y = CROPS[tmpl][2]
                    ox, oy = cx - (t0x + t1x) // 2, cy - (t0y + t1y) // 2
                    self.assertLessEqual(abs(oy), 2)
                    px, py = laby.point(img, spec)
                    box = (bx0 + ox, by0 + oy, bx1 + ox, by1 + oy)
                    for corner in ((px - sx, py - sy), (px + sx, py + sy)):
                        self.assertTrue(inside(corner, box), (corner, box))

    def test_story_and_camp_taps(self):
        cases = (
            (GC, 'skip_popup_story', 'skip_buttons', laby.SKIP_CONFIRM, laby.TAP_OFFSET, STORY_CONFIRM_BOX),
            (AL, 'camp_heroes_conv2_tirel', 'camp_back', laby.CAMP_BACK, (6, 4), (12, 8, 98, 42)),
            (AL, 'camp_choose_topic_tirel', 'camp_back', laby.CAMP_TOPIC_BACK, (6, 4), (12, 8, 98, 42)),
            (AL, 'camp_topic_dialogue_tirel', 'dialog_mark', laby.DIALOG_TAP, (30, 10), (100, 430, 860, 530)),
        )
        regions = {'skip_buttons': laby.SKIP_BUTTONS_REGION, 'camp_back': ((0, 0, 1184, 60), 'L'),
                   'dialog_mark': laby.DIALOG_MARK_REGION}
        for src, stem, tmpl, spec, (sx, sy), (bx0, by0, bx1, by1) in cases:
            for size, img in self.frames(src, stem):
                with self.subTest(frame=stem, size=size):
                    score, _, (cx, cy) = self.v._mark(img, tmpl, regions[tmpl])
                    self.assertGreaterEqual(score, 0.8)
                    t0x, t0y, t1x, t1y = CROPS[tmpl][2]
                    ox, oy = cx - (t0x + t1x) // 2, cy - (t0y + t1y) // 2
                    px, py = laby.point(img, spec)
                    for corner in ((px - sx, py - sy), (px + sx, py + sy)):
                        self.assertTrue(inside(corner, (bx0 + ox, by0 + oy, bx1 + ox, by1 + oy)), corner)

    def test_title_and_area_crops_hold_the_text(self):
        base = load_frame(str(frame_path(AL, 'area_select_tirel', '960x540')))
        for spec in (laby.LABYRINTH_TITLE_REGIONS['area_select'], laby.AREA_NAME_REGIONS['area_select']):
            x0, y0, x1, y1 = spec[0]
            text = base[y0 + 3:y1 - 3, x0 + 3:x1 - 3]
            for size, img in self.frames(AL, 'area_select_tirel'):
                with self.subTest(region=spec, size=size):
                    score, (x, y) = laby.Vision.best(img, text, laby.region(img, spec))
                    self.assertGreaterEqual(score, 0.8)
                    rx0, ry0, _, _ = laby.region(img, spec)
                    self.assertLessEqual(abs(x - rx0 - 3), 2)
                    self.assertLessEqual(abs(y - ry0 - 3), 2)

    def test_paid_retry_tap_is_never_inside_leave(self):
        for size, img in self.frames(AL, 'failed_retry_paid'):
            box = laby.region(img, laby.RETRY_BOX)
            self.assertTrue(inside(laby.point(img, laby.RETRY), box))
            self.assertFalse(inside(laby.point(img, laby.LEAVE), box))

    def test_bubble_portal_topbar(self):
        for stem, bubble in (('deadend_s_npc_aither_tirel', True), ('junction_new_hall_corner_tirel', False),
                             ('deadend_e_chest_open_tirel', False)):
            for size, img in self.frames(AL, stem):
                with self.subTest(frame=stem, size=size):
                    got = self.v.npc_bubble(img)
                    self.assertEqual(got is not None, bubble)
                    if bubble:
                        self.assertLessEqual(abs(got[0] - 435 - layout(img)[1]), 3)
        for src, stem, portal in ((GC, 'skip_tutorial_labyrinth_clear_portal', True),
                                  (AL, 'junction_nesw_npc_tirel', False),
                                  (AL, 'deadend_s_npc_aither_tirel', False)):
            for size, img in self.frames(src, stem):
                with self.subTest(frame=stem, size=size):
                    self.assertEqual(self.v.portal_label(img) is not None, portal)
        for src, stem, ok in ((AL, 'junction_nesw_npc_tirel', True), (AL, 'deadend_s_npc_aither_tirel', True),
                              (AL, 'failed_retry_free', False), (AL, 'popup_camping_tirel', False),
                              (AL, 'map_junction_nw_tirel', False),
                              (GC, 'skip_tutorial_labyrinth_large_map', False)):
            for size, img in self.frames(src, stem):
                with self.subTest(frame=stem, size=size):
                    self.assertEqual(self.v.topbar_ok(img), ok)

    def test_morale_at_all_sizes(self):
        for src, stem, want in ((AL, 'junction_nesw_npc_tirel', 38), (AL, 'deadend_s_npc_aither_tirel', 29),
                                (AL, 'junction_nw_npc_tutorial_tirel', 47),
                                (GC, 'skip_tutorial_labyrinth_clear_portal', 20),
                                (AL, 'deadend_e_chest_open_tirel', 8)):
            for size, img in self.frames(src, stem):
                with self.subTest(frame=stem, size=size):
                    self.assertEqual(self.v.morale(img), want)

    def test_battle_auto_off_point(self):
        for stem, off in (('battle_auto_off', True), ('battle_auto_off_try_again', True), ('battle_auto_on', False),
                          ('battle_auto_locked', False)):
            for size, img in self.frames(GC, stem):
                with self.subTest(frame=stem, size=size):
                    self.assertEqual(self.v.battle_auto_off_point(img) is not None, off)

    def test_battle_auto_off_point_on_bright_scenery(self):
        for size, img in (*self.frames(GC, 'battle_auto_off'), *self.frames(GC, 'battle_auto_off_try_again')):
            x0, y0, x1, y1 = laby.region(img, laby.BATTLE_AUTO_REGION)
            lit = img.copy()
            corner = lit[y0:y1, x0:x1]
            np.maximum(corner, 120 * np.triu(np.ones(corner.shape[:2], np.uint8))[..., None], out=corner)
            with self.subTest(size=size):
                self.assertIsNotNone(self.v.battle_auto_off_point(lit))
                for dim in (0.6, 0.8):
                    self.assertIsNone(self.v.battle_auto_off_point((img * dim).astype(np.uint8)))
                    self.assertIsNone(self.v.battle_auto_off_point((lit * dim).astype(np.uint8)))
        boss = TOOL / 'calib' / 'video_20261129' / 'boss_battle.png'
        if boss.exists():
            self.assertIsNotNone(self.v.battle_auto_off_point(load_frame(str(boss))))

    def test_camp_topic_and_bubbles(self):
        for size, img in self.frames(AL, 'camp_choose_topic_tirel'):
            with self.subTest(size=size):
                self.assertEqual(self.v.screen(img), 'camp_topic')
                self.assertEqual(self.v.camp_topic(img), laby.point(img, laby.CAMP_TOPICS[0]))
                if img.shape[1] > laby.BASE_W:
                    self.assertEqual(self.v.up_arrows(img, laby.point(img, laby.CAMP_TOPICS[1])), 1)
        for size, img in self.frames(AL, 'camp_choose_topic_no3up_tirel'):
            with self.subTest(size=size):
                tops = [laby.point(img, p) for p in laby.CAMP_TOPICS]
                self.assertEqual([self.v.up_arrows(img, p) for p in tops], [1, 2])
                self.assertIsNone(self.v.camp_topic(img))
        for size, img in self.frames(AL, 'camp_heroes_conv2_tirel'):
            with self.subTest(size=size):
                self.assertEqual(len(self.v.camp_bubbles(img)), 4)

    def test_start_pin_found_white_and_not_covered(self):
        for stem in ('map_tirel_area1_waypoints', 'map_tirel_area1_start', 'map_tirel_area1_midroute',
                     'map_junction_nw_tirel'):
            for size, img in self.frames(AL, stem):
                with self.subTest(frame=stem, size=size):
                    a2 = self.v.area2_label_pin(img)
                    at = self.v.start_pin(img)
                    self.assertIsNotNone(at)
                    self.assertLessEqual(abs(at[0] - a2[0] - laby.START_PIN_DX), 3)
                    self.assertLessEqual(abs(at[1] - a2[1] - laby.START_PIN_DY), 3)
        for size, img in self.frames(AL, 'map_tirel_area1_start'):
            with self.subTest(frame='start grey area2', size=size):
                self.assertIsNone(self.v.pin_reached(img, self.v.area2_label_pin(img), laby.START_PIN_MATCH))
        pin = self.v.t['map_pin']
        th, tw = pin.shape[:2]
        for size, img in self.frames(AL, 'map_junction_nw_tirel'):
            with self.subTest(frame='junction_nw', size=size):
                at = self.v.area2_label_pin(img)
                self.assertIsNotNone(at)
                white = img.copy()
                white[at[1] - th // 2:at[1] - th // 2 + th, at[0] - tw // 2:at[0] - tw // 2 + tw] = pin
                self.assertIsNotNone(self.v.pin_reached(white, at))
                if layout(img)[0] == layout(img)[1]:
                    self.assertTrue(self.v.pin_covered(white, at))
        for size, img in self.frames(AL, 'map_tirel_area1_waypoints'):
            with self.subTest(frame='waypoints + button', size=size):
                at = self.v.start_pin(img)
                button = self.v.t['cmp_w']
                covered = img.copy()
                x0, y0 = at[0] + 6 - 22, at[1] + 20 - 22
                covered[y0:y0 + 44, x0:x0 + 44] = button
                self.assertTrue(self.v.pin_covered(covered, at))
                self.assertIsNone(self.v.start_pin(covered))

    def test_skip_button_ignores_skip_tutorial(self):
        for stem in ('skip_tutorial_labyrinth_clear_portal', 'skip_tutorial_labyrinth_large_map',
                     'skip_tutorial_battle_auto_speed', 'skip_tutorial_ready_supporter_auto'):
            for size, img in self.frames(GC, stem):
                with self.subTest(frame=stem, size=size):
                    self.assertIsNone(self.v.skip_point(img))
                    self.assertIsNotNone(self.v.skip_tutorial_point(img))


if __name__ == '__main__':
    unittest.main()
