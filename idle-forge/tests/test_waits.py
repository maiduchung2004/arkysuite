"""The fake clock advances only while the tool waits."""
from __future__ import annotations

import copy
import glob
import math
import os
import random
import re
import sys
import time
from types import SimpleNamespace

import _common  # noqa: E402
import forge  # noqa: E402
import run_waits  # noqa: E402
import i18n  # noqa: E402
from adb_game import AdbGame  # noqa: E402

i18n.set_language('en')
import numpy as np  # noqa: E402
import steam_window  # noqa: E402
from i18n import t  # noqa: E402

PICTURE_SECS = 0.05
CLOSE_AT = (480, 520)
RECONNECT_AT = steam_window.CONNECTION_TAP
ARROW_X = 319
ENDLESS = 1e9
JOBS = ('sell', 'fever', 'missions', 'claim_requests', 'upgrade', 'challenge')


class Picture(np.ndarray):
    world = None


class Clock:
    def __init__(self):
        self.now = time.time()

    def time(self):
        return self.now

    monotonic = perf_counter = time

    def sleep(self, secs):
        self.now += secs


class Stop:
    def __init__(self, clock):
        self.clock, self.pressed = clock, False

    def is_set(self):
        return self.pressed

    def set(self):
        self.pressed = True

    def wait(self, secs):
        if not self.pressed:
            self.clock.sleep(secs)
        return self.pressed


class World:
    screen, under, moves = 'main', None, 0
    full, count, stocked = False, 5, 1
    fever, tired = 'low', False
    mission, glow = 0, False
    dots, complete, shimmer, closes_under = (), False, False, False
    card, money = 0, 0
    ready_dots, lit = 0, False
    ask = None


class FakeVision:
    screen = staticmethod(lambda img: img.world.screen)
    is_screen = staticmethod(lambda img, state: img.world.screen == state)
    is_connection_error = staticmethod(lambda img: img.world.screen == 'connection')
    popup = staticmethod(lambda img: img.world.screen if img.world.screen in forge.POPUPS + forge.RESULTS else None)
    tap_close_point = staticmethod(lambda img: None if img.world.screen == 'covered' else CLOSE_AT)
    storage_full = staticmethod(lambda img: img.world.full)
    storage_count = staticmethod(lambda img: None if img.world.count is None else (img.world.count, 380))
    sell_all_ready = staticmethod(lambda img: img.world.screen == 'storage')
    fever_active = staticmethod(lambda img: img.world.fever == 'on')
    fever_ready = staticmethod(lambda img: img.world.fever == 'full')
    artena_tired = staticmethod(lambda img: img.world.tired)
    mission_claimable = staticmethod(lambda img: img.world.glow)
    request_new = upgrade_new = staticmethod(lambda img: False)
    request_dot = staticmethod(lambda img: bool(img.world.dots))
    request_tab = staticmethod(lambda img: not img.world.under)
    request_claimable_dots = staticmethod(lambda img: [] if img.world.under else list(img.world.dots))
    request_dots_under_banner = staticmethod(lambda img: list(img.world.dots))
    request_leftmost_complete = staticmethod(lambda img: img.world.complete)
    upgrade_badge = staticmethod(lambda img: img.world.money > 0)
    price_arrows = staticmethod(lambda img: [(ARROW_X, 470)] if img.world.money > 0 else [])
    upgrades_left = staticmethod(lambda img: img.world.money > 0)
    challenge_dots = staticmethod(lambda img: img.world.ready_dots)
    challenge_button = staticmethod(lambda img: 'lit' if img.world.lit else 'off')
    button_style = staticmethod(lambda img: (0.0, 0.0, 0))
    retry_confirm = staticmethod(lambda img: img.world.ask if img.world.screen == 'covered' and not img.world.under else None)
    diagnose = staticmethod(lambda img: '')
    stamina = staticmethod(lambda img: 12 if img.world.tired else 610)
    t = {'fever_100': None}
    best = staticmethod(lambda img, tmpl, region: (0.95, (0, 0)))


PLACES = {
    'main': {'storage': forge.STORAGE_TAP, 'fever': forge.FEVER_TAP, 'mission': forge.MISSION_TAP, 'request': forge.REQUEST_TAP,
             'upgrade': forge.UPGRADE_BTN, 'promotion': forge.CHALLENGE_LABEL},
    'storage': {'sell all': forge.SELL_ALL},
    'request': {'request card': (min(200 + forge.REQUEST_CARD_DX, forge.REQUEST_CARD_MAX_X), forge.REQUEST_CARD_Y)},
    'upgrade': {'price': (ARROW_X + forge.PRICE_TAP_DX, forge.PRICE_TAP_Y), 'close upgrade': forge.UPGRADE_CLOSE},
    'challenge': {'challenge': forge.CHALLENGE_BTN},
    'challenge_success': {'confirm': forge.CONFIRM_BTN},
    'challenge_failed': {'back': forge.BACK_BTN, 'retry': forge.RETRY_BTN},
    'covered': {'confirm retry': forge.RETRY_CONFIRM_BTN},
    'connection': {'reconnect': RECONNECT_AT},
}


def fight(w, result='challenge_success'):
    w.screen, w.after = 'challenge_run', result


def opens(screen):
    return lambda w: setattr(w, 'screen', screen)


def sell(w):
    w.screen, w.full, w.count, w.stocked = 'main', False, 0, 0


def claim(w):
    w.dots = ()


def next_mission(w):
    w.mission, w.glow = w.mission + 1, False


def buy(w):
    w.card, w.money = w.card + 1, w.money - 1


def leave_result(w):
    w.screen, w.ready_dots = 'main', 0


EFFECTS = {'storage': opens('storage'), 'sell all': sell, 'fever': lambda w: setattr(w, 'fever', 'on'), 'mission': next_mission,
           'request': opens('request'), 'request card': claim, 'close': opens('main'), 'upgrade': opens('upgrade'), 'price': buy,
           'close upgrade': opens('main'), 'promotion': opens('challenge'), 'challenge': fight, 'confirm': leave_result,
           'back': leave_result, 'retry': fight, 'confirm retry': fight}


class FakeGame:
    last_capture_ms, last_raw, via_adb = PICTURE_SECS * 1000.0, None, False
    alive = staticmethod(lambda: True)
    content_width = staticmethod(lambda: 1280)
    cursor_on_game = staticmethod(lambda: None)
    prepare = staticmethod(lambda: None)

    def __init__(self, clock, world, react, each, goal):
        self.clock, self.world, self.react, self.each, self.goal = clock, world, react, each, goal
        self.taps, self.looks, self.wrong = [], 0, []
        self.run_since, self.hidden, self.shown_at, self.minimized_until = None, None, 0.0, 0.0
        self.spins = False

    def minimized(self):
        return self.clock.now < self.minimized_until

    def capture(self):
        self.looks += 1
        w = self.world
        if self.each:
            self.each(self)
        if self.goal and self.goal(self):
            self.bot.stop()
        if w.screen != 'challenge_run':
            self.run_since = None
        else:
            self.run_since = self.run_since or self.clock.now
            if self.clock.now - self.run_since >= 2.0:
                w.screen = w.after
        seen = copy.copy(w)
        img = np.zeros((forge.BASE_H, forge.BASE_W, 3), np.uint8).view(Picture)
        if w.screen is None or w.screen == 'connection':
            img[300:400] = self.looks % 2 * 200 if w.moves else 0
        elif w.screen == 'storage':
            img[100:400, 200:700] = 120 * w.stocked
        elif w.screen == 'upgrade':
            img[250:480] = 40 * (w.card % 5) + 20
        elif w.screen == 'request' and w.shimmer:
            x0, y0, x1, y1 = forge.REQUEST_BAND
            img[y0:y1, x0:x1] = self.looks % 2 * 200
        elif w.screen == 'main':
            x0, y0, x1, y1 = forge.MISSION_CARD
            img[y0:y1, x0:x1] = 60 * (w.mission % 4)
        if self.spins:
            for top in steam_window.LOADING_TIPS_Y:
                img[top:top + 13, 474:487] = 255
        img.world = seen
        self.clock.now += PICTURE_SECS
        return img

    def named(self, point):
        if point == CLOSE_AT and self.world.screen in forge.POPUPS:
            return 'close'
        return next((name for name, at in PLACES.get(self.world.screen, {}).items() if at == point), None)

    def pointer_moves(self):
        pass

    def click(self, bx, by, hold=None, before_down=None):
        self.pointer_moves()
        if before_down:
            before_down()
        name = self.named((bx, by))
        self.taps.append((name, self.clock.now))
        if name == 'close' and self.world.screen == self.world.under == 'request' and not self.world.dots:
            if self.world.closes_under:
                self.hidden, self.world.under, self.world.screen = None, None, 'main'
        elif name is None or (self.world.under and name != 'reconnect') or (name == 'sell all' and not self.world.stocked):
            self.wrong.append((self.world.screen, (bx, by)))
        elif not (self.react and self.react(self, name)) and name in EFFECTS:
            EFFECTS[name](self.world)

    def times(self, name):
        return [at for tapped, at in self.taps if tapped == name]

    def hide(self, screen, moves=1):
        if self.hidden is None:
            self.hidden = self.world.screen, self.clock.now
            self.world.under, self.world.screen, self.world.moves = self.hidden[0], screen, moves

    def show(self):
        if self.hidden:
            if self.world.screen in ('covered', 'connection', None, 'request'):
                self.world.screen = self.hidden[0]
            self.world.under, self.hidden, self.shown_at = None, None, self.clock.now

    def hidden_secs(self):
        return self.clock.now - self.hidden[1] if self.hidden else 0.0


def play(world, react=None, each=None, goal=None, setup=None, limit=400.0, **cfg):
    clock = Clock()
    logs, shown = [], []
    w = World()
    for name, value in world.items():
        setattr(w, name, value)
    game = FakeGame(clock, w, react, each, goal)
    settings = forge.Settings(**{'tap_delay': False, 'tap_offset': False, 'sell_at': 30, **dict.fromkeys(JOBS, True), **cfg})
    bot = forge.ForgeBot(game, settings, on_log=lambda m, level: (logs.append(m), shown.append((level, m[9:]))),
                         vision=FakeVision())
    bot._stop, bot._stop_now = Stop(clock), Stop(clock)
    game.bot, game.began, game.logs, game.shown = bot, clock.now, logs, shown
    if setup:
        setup(bot)
    real_time, forge.time, run_waits.time = forge.time, clock, clock
    real_capture = game.capture

    def capture():
        if clock.now - game.began > limit:
            bot.stop(now=True)
            game.wrong.append('the run did not end')
        return real_capture()
    game.capture = capture
    try:
        bot._run()
    finally:
        forge.time = run_waits.time = real_time
    game.secs = clock.now - game.began
    return bot, game


def after_a_loss(bot):
    bot._after_loss, bot._verdict = True, 'bought'


def fight_again(bot):
    after_a_loss(bot)
    bot._retry_until = ENDLESS * 10


COUNTED = {'sell all': 'sold', 'fever': 'fevers', 'mission': 'missions', 'request card': 'requests', 'price': 'upgrades',
           'confirm': 'challenges', 'back': 'challenge_fails', 'retry': 'challenge_fails'}
STEPS = {
    'storage': dict(world=dict(count=300)), 'sell all': dict(world=dict(count=300)), 'fever': dict(world=dict(fever='full')),
    'mission': dict(world=dict(glow=True)), 'request': dict(world=dict(dots=(200,), complete=True)),
    'request card': dict(world=dict(dots=(200,), complete=True)), 'close': dict(world=dict(screen='levelup')),
    'upgrade': dict(world=dict(money=1)), 'price': dict(world=dict(money=1)), 'close upgrade': dict(world=dict(money=1)),
    'promotion': dict(world=dict(ready_dots=4, lit=True)), 'challenge': dict(world=dict(ready_dots=4, lit=True)),
    'confirm': dict(world=dict(screen='challenge_success', ready_dots=4)), 'back': dict(world=dict(screen='challenge_failed')),
    'retry': dict(world=dict(screen='challenge_failed'), setup=after_a_loss),
    'confirm retry': dict(world=dict(screen='covered', ask='lit'), setup=fight_again),
}
OPENING = ('storage', 'request', 'promotion')
NAMES = {'storage': 'what_storage', 'mission': 'what_mission', 'request': 'zone_request', 'request card': 'what_request_card',
         'close upgrade': 'what_close_upgrade'}
LABELS = {'sell all': 'Sell All', 'upgrade': 'Upgrade', 'promotion': 'Challenge', 'challenge': 'Challenge', 'confirm': 'Confirm',
          'back': 'Back', 'retry': 'Retry', 'confirm retry': 'Confirm'}


def start(step, react=None, each=None, goal=None, **cfg):
    game = STEPS[step]
    if step == 'confirm retry':
        world = dict(game['world'], screen='challenge_failed')

        def ask(g, name):
            if name == 'retry':
                g.world.screen, g.world.ask = 'covered', 'lit'
                return True
            return bool(react and react(g, name))
        return play(world, ask, each, goal, after_a_loss, **cfg)
    return play(game['world'], react, each, goal, game.get('setup'), **cfg)


def ignore(step, times):
    def react(g, name):
        return name == step and len(g.times(step)) <= times
    return react


def finished(step):
    def goal(g):
        return (len(g.times(step)) > 0 and g.world.screen == 'main' and not g.world.under and not g.hidden
                and g.clock.now - max(g.taps[-1][1], g.shown_at) >= 7.0)
    return goal


def apart(times, secs=forge.ANSWER_WAIT, slack=0.5):
    return all(secs <= b - a < secs + slack for a, b in zip(times, times[1:]))


def ignored_result(step):
    if step == 'fever':
        return t('err_fever_no_effect', n=forge.TAPS)
    if step == 'close':
        return t('err_popup_stuck', what=t('scr_levelup'))
    if step == 'price':
        return t('err_upgrade_no_change', n=forge.TAPS)
    return t('err_no_effect', what=t(NAMES[step]) if step in NAMES else LABELS[step], n=forge.TAPS)


def counted(bot, step, times=1):
    return step not in COUNTED or getattr(bot, COUNTED[step]) == times


def seen(bot, game):
    return f'{bot.outcome} {bot.result} {[(name, round(at - game.began, 1)) for name, at in game.taps]} {game.wrong}'


def ignored_taps():
    for step in STEPS:
        for times in range(forge.TAPS):
            bot, game = start(step, ignore(step, times), goal=finished(step))
            taps = game.times(step)
            yield (bot.outcome == 'stopped' and len(taps) == times + 1 and apart(taps) and counted(bot, step)
                   and not game.wrong), f'{step}: {times} taps ignored, the next one works', seen(bot, game)
        bot, game = start(step, ignore(step, 99))
        taps = game.times(step)
        yield (bot.outcome == 'failed' and ignored_result(step) in bot.result and len(taps) == forge.TAPS
               and apart([*taps, game.clock.now]) and counted(bot, step, 0) and game.taps[-1][0] == step and not game.wrong), \
            f'{step}: every tap ignored, stop 5 s after tap {forge.TAPS}', seen(bot, game)


def late_success():
    for step in STEPS:
        def works_late(g):
            taps = g.times(step)
            if len(taps) == forge.TAPS and g.clock.now - taps[-1] >= forge.ANSWER_WAIT - 0.3 and not getattr(g, 'worked', False):
                g.worked = True
                EFFECTS[step](g.world)
        bot, game = start(step, ignore(step, 99), works_late, finished(step))
        yield (bot.outcome == 'stopped' and len(game.times(step)) == forge.TAPS and counted(bot, step) and not game.wrong), \
            f'{step}: works {forge.ANSWER_WAIT - 0.3:.1f} s after the last tap', seen(bot, game)


def hidden_after(step, screen, secs, works=False, moves=1):
    def react(g, name):
        if name == 'reconnect':
            return True
        if name == step and len(g.times(step)) == 1:
            if works:
                EFFECTS[step](g.world)
            g.hide(screen, moves)
            return True
        return False

    def each(g):
        if g.hidden and g.hidden_secs() >= secs:
            g.show()
    return react, each


HIDING = {'covered': ('covered', 13.0, 1), 'connection': ('connection', 40.0, 1), 'moving unknown': (None, 45.0, 1),
          'still unknown': (None, 25.0, 0)}


def hidden_screens():
    for step in STEPS:
        for how, (screen, secs, moves) in HIDING.items():
            if step == 'confirm retry' and screen is None:
                secs = min(secs, forge.CHALLENGE_WAIT - 3.0)
            for works in (True, False):
                react, each = hidden_after(step, screen, secs, works, moves)
                bot, game = start(step, react, each, finished(step))
                taps = game.times(step)
                early = [at for _name, at in game.taps if _name != 'reconnect' and taps[0] < at < taps[0] + secs]
                ok = (bot.outcome == 'stopped' and counted(bot, step) and not game.wrong and not early
                      and len(taps) == (1 if works else 2) and (works or taps[1] - taps[0] >= secs))
                yield ok, f'{step}: {how} for {secs:.0f} s after the tap, tap {"worked" if works else "lost"}', seen(bot, game)


LIMITS = {'covered': (forge.UNKNOWN_WAIT, t('err_unknown_popup')), 'connection': (forge.CONNECTION_WAIT, t('err_connection')),
          'moving unknown': (forge.UNKNOWN_WAIT, t('err_unknown_screen', secs=60)),
          'still unknown': (forge.UNKNOWN_WAIT, t('err_unknown_screen', secs=60))}


def hidden_reason(step, how):
    if step == 'sell all' and how != 'connection':
        return t('err_unexpected', what='Sell All', seen=forge.screen_text(HIDING[how][0]))
    if step == 'price' and how != 'connection':
        return t('err_upgrade_no_change', n=1)
    return LIMITS[how][1]


def hidden_for_good():
    for step in STEPS:
        for how, (screen, _secs, moves) in HIDING.items():
            react, each = hidden_after(step, screen, ENDLESS, False, moves)
            bot, game = start(step, react, each)
            tapped = game.times(step)
            waited = game.clock.now - tapped[0]
            limit = LIMITS[how][0]
            again = game.times('reconnect')
            ok = (bot.outcome == 'failed' and hidden_reason(step, how) in bot.result and len(tapped) == 1
                  and limit <= waited < limit + 0.8 and not game.wrong and len(again) == (12 if how == 'connection' else 0) and apart(again, forge.CONNECTION_TAP_EVERY))
            yield ok, f'{step}: {how} for good after the tap', f'{waited:.1f} s, {seen(bot, game)}'


def interrupted_taps():
    for step in STEPS:
        def react(g, name):
            if name == step and len(g.times(step)) == 1:
                g.hide('connection')
            return name in (step, 'reconnect')

        def each(g):
            if g.hidden and g.hidden_secs() >= 7.0:
                g.show()
        bot, game = start(step, react, each)
        times = forge.TAPS + (step not in ('sell all', 'price'))
        yield (bot.outcome == 'failed' and ignored_result(step) in bot.result and len(game.times(step)) == times
               and counted(bot, step, 0) and not game.wrong), \
            f'{step}: a tap interrupted by the lost connection is no failed tap', seen(bot, game)


def message_at_every_picture():
    for step in STEPS:
        bot, game = start(step, goal=finished(step))
        pictures = game.looks
        broken = []
        for at in range(2, pictures + 1):
            def each(g):
                if g.looks == at and g.world.screen != 'challenge_run':
                    g.hide('connection')
                elif g.hidden and g.hidden_secs() >= 7.0:
                    g.show()
            bot, game = start(step, None, each, finished(step))
            again = len(game.times('reconnect'))
            if bot.outcome != 'stopped' or game.wrong or not counted(bot, step) \
                    or len(game.times(step)) > (2 if step in OPENING else 1) or (game.hidden is None and again not in (0, 2)):
                broken.append(f'{at}: {seen(bot, game)}')
        yield not broken and pictures > 5, f'{step}: connection lost for 7 s at any of {pictures} pictures', '; '.join(broken[:2])


def shows_only(g, screen, under='main'):
    g.world.screen, g.world.under, g.world.moves = screen, None if screen == under else under, 1


def long_rest_after_a_hidden_picture():
    def each(g):
        at = g.clock.now - g.began
        shows_only(g, 'covered' if 1.0 <= at < 1.1 or 62.0 <= at < 82.0 else 'main')
    bot, game = play({}, None, each, lambda g: g.clock.now - g.began > 150.0, check_every=60)
    yield bot.outcome == 'stopped' and not game.wrong, \
        'one covered picture, one look at the forge, a rest of 60 s: the next covered screen gets its own wait', seen(bot, game)


def first_stop_under_the_spinner():
    def each(g):
        g.spins = g.clock.now - g.began >= 1.0
        shows_only(g, 'covered' if g.spins else 'main')
        if g.clock.now - g.began >= 5.0:
            g.bot.stop()
    bot, game = play({}, None, each, check_every=3)
    yield bot.outcome == 'stopped' and game.secs < 7.0, 'the first Stop under the spinner ends the run', seen(bot, game)


def spinner_before_a_repeated_tap():
    """The server answers the first tap 2.2 s after its spinner."""
    def run(step, spins, answer, dark=0.0):
        def since(g):
            return g.clock.now - g.times(step)[0] if g.times(step) else -1.0

        def each(g):
            g.spins = spins(since(g))
            if dark and 10.0 <= since(g) < 10.0 + dark:
                g.hide('covered')
            elif dark and since(g) >= 10.0 + dark:
                g.show()
            if since(g) >= answer and not getattr(g, 'worked', False):
                g.worked = True
                EFFECTS[step](g.world)
        return start(step, lambda g, name: name == step and since(g) < answer, each, lambda g: since(g) >= answer + 7.0, tap_delay=True)

    for step in STEPS:
        for begin in (0.8, *(2.2 + i / 10 for i in range(8))):
            bot, game = run(step, lambda at: begin <= at < 10.0, 12.2)
            late = [at for at in game.times(step) if begin + 2 * PICTURE_SECS <= at - game.times(step)[0] < 12.2]
            yield (bot.outcome == 'stopped' and not late and not game.wrong
                   and (step not in ('sell all', 'price', 'request card') or counted(bot, step))), \
                f'{step}: spinner from {begin:.1f} s to 10 s, answer at 12.2 s: no tap in between', seen(bot, game)
        bot, game = run(step, lambda at: 1.0 <= at < 10.0, 15.2, 3.0)
        yield not [at for at in game.times(step) if 1.0 <= at - game.times(step)[0] < 15.2], \
            f'{step}: spinner from 1 s to 10 s, covered to 13 s, answer at 15.2 s: no tap in between', seen(bot, game)
        bot, game = run(step, lambda at: at >= 0.5 and at % 2 < 1, ENDLESS)
        yield bot.outcome == 'failed' and len(game.times(step)) == 1 and game.secs - bot.spinner_secs < forge.UNKNOWN_WAIT + 7 and counted(bot, step, 0), \
            f'{step}: a spinner that blinks every second: no second tap and the run ends', f'{game.secs:.0f} s {seen(bot, game)}'


def panel_that_settles_after_the_spinner():
    bot, game = play({}, None, limit=5.0)
    clock, shown = game.clock, []
    real_time, forge.time, run_waits.time = forge.time, clock, clock

    def look():
        clock.sleep(6.0 if len(shown) == 1 else 0.05)
        if len(shown) == 1:
            bot.spinner_secs += 6.0
        shown.append(np.full((8, 8, 3), 40 * min(len(shown), 4), np.uint8))
        return shown[-1]
    bot.look, bot.see, bot.nap = look, lambda _img: 'challenge', clock.sleep
    try:
        img = bot.settle('challenge', None)
    finally:
        forge.time = run_waits.time = real_time
    yield img is shown[-1] and len(shown) > 5, 'a panel that still moves after a spinner of 6 s is waited for', len(shown)


def dead_connection():
    for clear in (0.0, 0.3, 1.0, 5.0):
        for spinner, hidden in ((0.0, 'covered'), (8.0, 'covered'), (16.0, None)):
            for world, every in (({}, 5), ({}, 15), ({}, 60), (dict(count=300), 5)):
                def each(g):
                    taps = g.times('reconnect')
                    if not taps:
                        if g.clock.now - g.began >= 1.0:
                            g.first = getattr(g, 'first', g.clock.now)
                            shows_only(g, 'connection')
                        return
                    g.spins = hidden is not None and clear <= g.clock.now - taps[-1] < clear + spinner
                    if getattr(g, 'answered', 0) < len(taps):
                        g.answered = len(taps)
                        shows_only(g, 'main')
                    elif g.clock.now - taps[-1] >= clear + spinner:
                        shows_only(g, 'connection')
                    elif g.clock.now - taps[-1] >= clear:
                        shows_only(g, hidden)
                bot, game = play(world, lambda g, name: True, each, check_every=every)
                taps = game.times('reconnect')
                yield (bot.outcome == 'failed' and t('err_connection') in bot.result and 60.0 <= game.clock.now - game.first <= 75.0 + (0 if hidden else 10)
                       and all(b - a >= forge.CONNECTION_TAP_EVERY for a, b in zip(taps, taps[1:])) and not game.wrong), \
                    f'connection dead for good, the forge in sight for {clear or "one picture"}, {"spinner" if hidden else "unknown picture"} {spinner:.0f} s, ' \
                    f'{world or "no work"}, look every {every} s', \
                    f'{game.clock.now - game.first:.1f} s, {seen(bot, game)}'


def two_losses():
    for every in (5, 60):
        for away, spinner in ((20.0, 0.0), (30.0, 12.0), (5.0, 0.0), (17.0, 12.0)):
            def each(g):
                at = g.clock.now - g.began
                g.world.screen, g.world.under, g.world.moves = 'main', None, 0
                if g.looks > 1 and at < 41.0 or 41.0 + away <= at < 81.0 + away:
                    shows_only(g, 'connection')
                elif 43.0 <= at < 43.0 + spinner:
                    shows_only(g, 'covered')
            bot, game = play({}, lambda g, name: True, each, goal=lambda g: g.clock.now - g.began > 90.0 + away, check_every=every)
            about = f'{away - spinner:.0f} s of forge and {spinner:.0f} s of spinner between two messages of 40 s, look every {every} s'
            if away - spinner > forge.SAME_LOSS:
                yield bot.outcome == 'stopped' and not game.wrong, f'{about}: two losses, goes on', seen(bot, game)
            else:
                yield bot.outcome == 'failed' and t('err_connection') in bot.result and 59.5 <= game.clock.now - game.taps[0][1] < 62.0, \
                    f'{about}: one loss', seen(bot, game)


def rests_after_a_loss():
    for name, world in (('no work', {}), ('Mission', dict(glow=True)), ('FEVER', dict(fever='full'))):
        def each(g):
            g.looked = [*getattr(g, 'looked', []), g.clock.now]
            shows_only(g, 'connection' if g.looks > 1 and not g.taps else 'main')
        bot, game = play(world, lambda g, name: name == 'reconnect', each, goal=lambda g: g.clock.now - g.began > 100.0, check_every=60)
        lost = game.taps[0][1]
        rests = [(a - lost, b - a) for a, b in zip(game.looked, game.looked[1:]) if a > lost]
        yield (bot.outcome == 'stopped' and all(gap < 1.2 for at, gap in rests if at < 14.0) and max(gap for _at, gap in rests) > 59.0
               and len(rests) < 45 and not game.wrong), \
            f'{name}: 15 s of looks at most 1 s apart after the message, then every 60 s again', f'{rests[:40]} {seen(bot, game)}'


def message_gone_before_the_tap():
    for step in [step for step in STEPS if step != 'close upgrade']:
        for shows in (0.05, 1.0):
            def each(g):
                taps = g.times(step)
                if not g.times('reconnect'):
                    if g.looks > 1:
                        g.hide('connection')
                elif taps and not getattr(g, 'blinked', False) and g.clock.now - taps[-1] >= 1.5:
                    g.blinked = True
                    g.hide('connection')
                elif g.hidden and (not taps or g.hidden_secs() >= shows):
                    g.show()
            bot, game = start(step, ignore(step, 99), each)
            taps = game.times(step)
            yield (bot.outcome == 'failed' and ignored_result(step) in bot.result and len(taps) == forge.TAPS and apart(taps[1:])
                   and len(game.times('reconnect')) == 1 and counted(bot, step, 0) and not game.wrong), \
                f'{step}: the message back for {shows} s and gone before its tap: still {forge.TAPS} taps', seen(bot, game)


def one_picture_like_the_message():
    def every_ten_seconds(g):
        at = int((g.clock.now - g.began) // 10)
        shows_only(g, 'connection' if at > getattr(g, 'last', 0) else 'main')
        g.last = at
    bot, game = play({}, each=every_ten_seconds, goal=lambda g: g.clock.now - g.began > 180.0)
    yield (bot.outcome == 'stopped' and not game.taps and game.last == 18 and t('log_connection_lost') not in ' '.join(game.logs)), \
        'a picture like the message every 10 s for 3 minutes: no tap, no stop', seen(bot, game)
    for step in STEPS:
        bot, game = start(step, goal=finished(step))
        pictures, names, broken = game.looks, [name for name, _at in game.taps], []
        for at in range(2, pictures + 1):
            def each(g):
                if g.looks == at:
                    g.hide('connection')
                else:
                    g.show()
            bot, game = start(step, None, each, finished(step))
            if bot.outcome != 'stopped' or game.wrong or not counted(bot, step) or [name for name, _at in game.taps] != names:
                broken.append(f'{at}: {seen(bot, game)}')
        yield not broken and pictures > 5, f'{step}: any of {pictures} pictures looks like the message: nothing changes', '; '.join(broken[:2])


def answer_that_never_comes():
    for step in STEPS:
        for hidden, clear in ((10.0, 0.0), (0.9, 3.0), (0.9, 2.9), (0.0, 2.0)) if step in POPUP_STEPS else \
                ((10.0, 0.0), (3.0, 3.0), (3.1, 2.9), (0.0, 2.0)):
            def react(g, name):
                if name != step:
                    return False
                g.home = g.world.screen, g.world.ask
                return True

            def each(g):
                if not g.times(step):
                    return
                at = (g.clock.now - g.times(step)[0]) % (hidden + clear + 0.1)
                g.world.screen, g.world.ask, g.world.under = *g.home, None
                if at < hidden or (not hidden and at < 0.1):
                    g.world.screen, g.world.under = 'covered', g.home[0]
            bot, game = start(step, react, each)
            ends = forge.TAPS * forge.UNKNOWN_WAIT + forge.CHALLENGE_WAIT
            yield (bot.outcome == 'failed' and game.secs <= ends and len(game.times(step)) <= forge.TAPS and not game.wrong
                   and (counted(bot, step, 0) or step in RESULT_STEPS)), \
                f'{step}: ignored, covered {hidden or "one picture"} and seen {clear or "one picture"} in turn: ends', \
                f'{game.secs:.1f} s, {seen(bot, game)}'


RESULT_STEPS = ('confirm', 'back', 'retry')
POPUP_STEPS = ('close', 'challenge', *RESULT_STEPS, 'confirm retry')
MISSING = {'storage': dict(count=5), 'fever': dict(fever='low'), 'mission': dict(glow=False), 'request': dict(dots=()),
           'request card': dict(dots=()), 'upgrade': dict(money=0), 'promotion': dict(ready_dots=0)}


def button_missing_for_one_picture():
    for step, missing in MISSING.items():
        for number in range(4):
            def each(g):
                for name, value in getattr(g, 'kept', {}).items():
                    setattr(g.world, name, value)
                g.kept = {}
                taps = g.times(step)
                if not taps or g.clock.now - taps[-1] <= forge.ANSWER_WAIT - 0.1:
                    g.late = 0
                    return
                if g.late == number:
                    g.kept = {name: getattr(g.world, name) for name in missing}
                    for name, value in missing.items():
                        setattr(g.world, name, value)
                g.late += 1
            bot, game = start(step, ignore(step, 99), each)
            taps = game.times(step)
            yield (bot.outcome == 'failed' and ignored_result(step) in bot.result and len(taps) == forge.TAPS and apart(taps)
                   and not game.wrong), f'{step}: button missing on picture {number} after the wait: still {forge.TAPS} taps', seen(bot, game)

    def dots_blink(g):
        g.world.dots = () if g.times('request card') and g.looks % 20 < 3 else (200,)
    bot, game = start('request card', ignore('request card', 99), dots_blink)
    yield (bot.outcome == 'failed' and ignored_result('request card') in bot.result and len(game.times('request card')) == forge.TAPS
           and apart(game.times('request card'), slack=1.0)), 'request card: dots that blink do not start the 5 s again', seen(bot, game)


def popup_that_comes_back():
    for step in ('close', 'confirm', 'back', 'retry', 'confirm retry'):
        for times, dark in ((1, 0.1), (2, 0.1), (99, 0.1), (1, 0.8), (2, 0.8), (99, 0.8)):
            def react(g, name):
                if name == step and len(g.times(step)) <= times:
                    g.hide('covered')
                    return True
                return False

            def each(g):
                if g.hidden and g.hidden_secs() >= dark:
                    g.show()
            bot, game = start(step, react, each, finished(step))
            taps = game.times(step)
            if times < forge.TAPS:
                ok = bot.outcome == 'stopped' and len(taps) == times + 1 and counted(bot, step)
            else:
                ok = (bot.outcome == 'failed' and ignored_result(step) in bot.result and len(taps) == forge.TAPS and counted(bot, step, 0)
                      and game.clock.now - taps[-1] >= forge.ANSWER_WAIT)
            yield ok and all(b - a >= forge.ANSWER_WAIT for a, b in zip(taps, taps[1:])) and not game.wrong, \
                f'{step}: the same popup is back after {dark} s of dark, {times} times', seen(bot, game)


def popups_in_a_row():
    for screen in ('covered', None):
        for lost in range(forge.TAPS):
            popups = 4

            def react(g, name):
                if len(g.times(name)) % (lost + 1) == 0 and len(g.times(name)) < popups * (lost + 1):
                    g.hide(screen)
                    return True
                return len(g.times(name)) % (lost + 1) != 0

            def each(g):
                if g.hidden and g.hidden_secs() >= 2.5:
                    g.show()
            bot, game = start('close', react, each, finished('close'))
            taps = game.times('close')
            firsts = taps[::lost + 1]
            yield (bot.outcome == 'stopped' and len(taps) == popups * (lost + 1) and not game.wrong
                   and all(apart(taps[i:i + lost + 1]) for i in range(0, len(taps), lost + 1))
                   and all(b - a < forge.ANSWER_WAIT * lost + 4.5 for a, b in zip(firsts, firsts[1:]))), \
                f'{popups} popups with 2.5 s of {screen or "unknown screen"} between, {lost} taps lost on each: each gets its own taps', \
                seen(bot, game)


def popup_that_always_comes_back():
    for step in ('close', 'confirm', 'back', 'retry', 'confirm retry'):
        for screen, dark in (('covered', 1.2), ('covered', 8.0), (None, 2.5)):
            def react(g, name):
                if name == step:
                    g.hide(screen)
                return name == step

            def each(g):
                if g.hidden and g.hidden_secs() >= dark:
                    g.show()
            bot, game = start(step, react, each)
            lasted = game.clock.now - game.times(step)[0]
            yield (bot.outcome == 'failed' and ignored_result(step) in bot.result and 59.0 <= lasted < 72.0 and not game.wrong), \
                f'{step}: back after {dark} s of {screen or "unknown screen"} for ever, stops after 60 s', seen(bot, game)


def result_popup_back_for_a_moment():
    for step in RESULT_STEPS:
        broken = []
        for shown in [0.05 * n for n in range(1, 31)]:
            def react(g, name):
                if name == step and len(g.times(step)) == 1:
                    g.hide('covered')
                    return True
                return False

            def each(g):
                if g.hidden and g.hidden_secs() >= 3.0:
                    g.show()
                    g.back_at = g.clock.now
                elif len(g.times(step)) == 1 and g.clock.now - getattr(g, 'back_at', ENDLESS * 10) >= shown:
                    g.back_at = ENDLESS * 10
                    EFFECTS[step](g.world)
            bot, game = start(step, react, each, finished(step))
            if bot.outcome != 'stopped' or not counted(bot, step) or game.wrong:
                broken.append(f'{shown:.2f} s: {seen(bot, game)}')
        yield not broken, f'{step}: the popup back after 3 s, gone by itself after 0.05 to 1.5 s: counted once', '; '.join(broken[:2])


def challenge_cut_by_a_loss():
    def react(g, name):
        if name == 'challenge' and len(g.times(name)) <= forge.TAPS + 1:
            g.hide('covered')
            return True
        return False

    def each(g):
        if g.hidden and g.world.screen == 'covered' and g.hidden_secs() >= 8.0:
            g.world.screen = 'connection'
        elif g.hidden and g.hidden_secs() >= 9.0:
            g.show()
    bot, game = start('challenge', react, each, finished('challenge'))
    yield (bot.outcome == 'stopped' and bot.challenges == 1 and len(game.times('challenge')) == forge.TAPS + 2
           and len(game.times('reconnect')) == forge.TAPS + 1 and not game.wrong), \
        f'{forge.TAPS + 1} Challenges cut by a lost connection are no Challenges without a fight', seen(bot, game)


def fight_without_an_end():
    def fighting(secs, unknown_every):
        def each(g):
            at = g.clock.now - g.began
            g.run_since = None
            if at >= secs:
                g.world.screen, g.world.under = 'main', None
            else:
                g.world.screen = None if unknown_every and at % unknown_every < 1.0 and at > 1.0 else 'challenge_run'
        return each
    stuck = t('err_challenge_stuck', secs=f'{forge.CHALLENGE_RUN_MAX:g}')
    bot, game = play({}, each=fighting(ENDLESS, 0))
    yield bot.outcome == 'failed' and stuck in bot.result and 40.0 <= game.secs < 42.0, 'a fight of more than 40 s', seen(bot, game)
    bot, game = play({}, each=fighting(ENDLESS, 7.0))
    yield (bot.outcome == 'failed' and stuck in bot.result and 100.0 <= game.secs < 103.0), \
        'a fight with an unknown picture now and then ends too', f'{game.secs:.1f} s, {seen(bot, game)}'
    bot, game = play({}, each=fighting(90.0, 7.0), goal=lambda g: g.clock.now - g.began > 95.0)
    yield bot.outcome == 'stopped' and not game.wrong, 'the same for 90 s: goes on', seen(bot, game)

    def ignored(g, name):
        if name == 'challenge':
            g.hide('covered')
        return name == 'challenge'

    def one_dark_picture(g):
        if g.hidden and g.hidden_secs() >= 0.1:
            g.show()
    bot, game = start('challenge', ignored, one_dark_picture)
    yield (bot.outcome == 'failed' and ignored_result('challenge') in bot.result and len(game.times('challenge')) == forge.TAPS
           and not game.wrong), 'Challenge without a fight three times in a row', seen(bot, game)

    def third_tap_works(g, name):
        return name == 'challenge' and len(g.times(name)) % forge.TAPS != 0 and ignored(g, name)

    def ready_again(g):
        one_dark_picture(g)
        if g.world.screen == 'main':
            g.world.ready_dots = len(forge.CHALLENGE_DOTS)
    bot, game = start('challenge', third_tap_works, ready_again, lambda g: len(g.times('confirm')) == 2 and g.world.screen == 'main')
    yield (bot.outcome == 'stopped' and len(game.times('challenge')) == 2 * forge.TAPS and bot.challenges == 2 and not game.wrong), \
        'a fight starts the count of Challenges without a fight again', seen(bot, game)


def spending():
    for step, world in (('sell all', dict(count=300)), ('price', dict(money=1))):
        def half_done(g):
            taps = g.times(step)
            if taps and g.clock.now - taps[0] >= 2.0 and not getattr(g, 'worked', False):
                g.worked = True
                g.world.stocked, g.world.count, g.world.card = 0, 0, g.world.card + 1
                g.world.money = 0
        bot, game = start(step, ignore(step, 99), half_done, finished(step))
        yield bot.outcome == 'stopped' and len(game.times(step)) == 1 and counted(bot, step) and not game.wrong, \
            f'{step}: the storage / card changed, no second tap, counted once', seen(bot, game)

        def press_stop(g):
            if g.times(step) and g.clock.now - g.times(step)[0] >= 2.0 and not g.bot.stopping:
                g.bot.stop()
        bot, game = start(step, ignore(step, 99), press_stop)
        yield len(game.times(step)) == 1 and counted(bot, step, 0) and bot.outcome == 'failed', \
            f'{step}: Stop during the wait, no second tap', seen(bot, game)
        bot, game = start(step, ignore(step, 99), max_minutes=0.05)
        yield len(game.times(step)) == 1 and counted(bot, step, 0) and bot.outcome == 'failed', \
            f'{step}: time is up during the wait, no second tap', seen(bot, game)

    def other_card(g):
        if g.world.screen == 'upgrade' and not g.taps[1:] and not getattr(g, 'moved', False) and g.looks > 12:
            g.moved, g.world.card = True, 7
    bot, game = play(dict(money=1), ignore('price', 99), other_card)
    yield counted(bot, 'price', 0) and bot.outcome == 'failed', 'price: a card that moved before the tap is no purchase', seen(bot, game)

    for differs, message, ignored in ((0, None, 1), (1, None, 1), (0, 1, 2), (1, 2, 1), (None, 1, 2)):
        pictures = []

        def after_the_wait(g):
            taps = g.times('sell all')
            if not taps or g.clock.now - taps[0] <= forge.ANSWER_WAIT:
                return
            g.world.stocked = int(len(pictures) != differs)
            if len(pictures) == message:
                g.hide('connection')
            elif g.hidden and g.hidden_secs() >= 3.0:
                g.show()
            pictures.append(g.looks)
        bot, game = play(dict(full=True), ignore('sell all', ignored), after_the_wait, finished('sell all'))
        yield (bot.outcome == 'stopped' and bot.sold == 1 and len(game.times('sell all')) == ignored + 1 and not game.wrong
               and len(game.times('reconnect')) == int(message is not None)), \
            f'sell all: after the wait picture {differs} differs, connection lost at {message}: goes on', seen(bot, game)


def stop_inside_a_tap(step, nth, when, presses, run):
    """Runs `run()` and presses Stop `presses` times inside the nth tap on `step`: right after its last picture was
    recognised, or while the pointer moves to the button (`pointer_moves`)."""
    real, taps = forge.ForgeBot.send_tap, []

    def send_tap(bot, img, point, *args, **kw):
        def press():
            for _ in range(presses):
                bot.stop()
        taps.append(bot.win.named(point))
        if taps[-1] != step or taps.count(step) != nth:
            return real(bot, img, point, *args, **kw)
        if when == 'recognised':
            press()
            return real(bot, img, point, *args, **kw)
        bot.win.pointer_moves = press
        try:
            return real(bot, img, point, *args, **kw)
        finally:
            del bot.win.pointer_moves
    forge.ForgeBot.send_tap = send_tap
    try:
        return run()
    finally:
        forge.ForgeBot.send_tap = real


def stop_before_a_tap():
    def lost(g):
        if g.clock.now - g.began >= 1.0:
            g.hide('connection')
    taps = [(step, nth, lambda step=step, nth=nth, **cfg: start(step, ignore(step, nth - 1), goal=finished(step), **cfg))
            for step in STEPS for nth in ((1, 2) if step in ('sell all', 'price') else (1,))]
    taps += [('reconnect', nth, lambda **cfg: play({}, each=lost, **cfg)) for nth in (1, 2)]
    for step, nth, job in taps:
        for when, tap_delay in (('recognised', False), ('pointer_moves', False), ('pointer_moves', True)):
            def run():
                random.seed(7)
                return job(tap_delay=tap_delay)
            at = f'{when}, random delay {"on" if tap_delay else "off"}'
            bot, game = stop_inside_a_tap(step, nth, when, 2, run)
            trace = '\n'.join(traces(bot))
            yield (bot.outcome == 'stopped' and len(game.times(step)) == nth - 1 and counted(bot, step, 0) and not game.wrong
                   and 'held back: stop asked for' in trace and 'may have been sent' not in trace), \
                f'{step}: Stop pressed twice inside tap {nth} ({at}): the tap is not sent', seen(bot, game)
            bot, game = stop_inside_a_tap(step, nth, when, 1, run)
            yield (bot.outcome == 'stopped' and len(game.times(step)) == nth and counted(bot, step, int(step != 'reconnect'))
                   and not game.wrong), \
                f'{step}: Stop pressed once inside tap {nth} ({at}): the job is finished', seen(bot, game)


def stop_inside_the_emulator_click():
    for route, stopped in ((route, stopped) for route in ('MaaTouch', 'input') for stopped in (False, True)):
        win, sent = AdbGame.__new__(AdbGame), []
        win.size, win.base = (960, 540), (960, 540)
        win._start_touch = lambda: sent.append('ready')

        def touch(*args, before_send=None):
            (before_send or args[-1])()
            sent.append('touch')
        win._input = touch
        win.touch = SimpleNamespace(tap=touch) if route == 'MaaTouch' else None

        def before_down():
            sent.append('check')
            if stopped:
                raise forge.StopRequested
        try:
            win.click(10, 20, before_down=before_down)
        except forge.StopRequested:
            pass
        yield sent == ['ready', 'check'] + ['touch'] * (not stopped), \
            f'emulator ({route}): asks right before the touch (stopped: {stopped})', sent


def waiting_in_the_main_loop():
    def shows(screen, secs, moves=1):
        def each(g):
            if g.clock.now - g.began < 1.0:
                return
            if g.clock.now - g.began < 1.0 + secs:
                g.hide(screen, moves)
            else:
                g.show()
        return each

    for how, (screen, secs, moves) in HIDING.items():
        bot, game = play({}, each=shows(screen, secs, moves), goal=lambda g: g.clock.now - g.began > secs + 6.0)
        yield bot.outcome == 'stopped' and not game.wrong, f'{how} for {secs:.0f} s, then the forge: goes on', seen(bot, game)
    for how, (limit, text) in LIMITS.items():
        screen, _secs, moves = HIDING[how]
        bot, game = play({}, each=shows(screen, ENDLESS, moves))
        yield (bot.outcome == 'failed' and text in bot.result and limit <= game.clock.now - game.hidden[1] < limit + 0.8
               and not game.wrong and len(game.taps) == (12 if how == 'connection' else 0)), f'{how} for good', seen(bot, game)

    def stop_pressed(g):
        shows('connection', ENDLESS)(g)
        if g.clock.now - g.began >= 8.0 and not g.bot.stopping:
            g.bot.stop()
    bot, game = play({}, each=stop_pressed)
    yield bot.outcome == 'stopped' and len(game.taps) == 1 and game.secs < 8.5, 'Stop ends the wait for the connection', seen(bot, game)
    bot, game = play({}, each=shows('connection', ENDLESS), max_minutes=0.2)
    yield bot.outcome == 'done' and 11.9 < game.secs < 13.0, 'the time limit ends the wait for the connection', seen(bot, game)

    def minimized(g):
        shows('covered', 13.0 + 100.0)(g)
        if g.clock.now - g.began >= 5.0 and not g.minimized_until:
            g.minimized_until = g.clock.now + 100.0
    bot, game = play({}, each=minimized, goal=lambda g: g.clock.now - g.began > 120.0, auto_restore=False)
    yield bot.outcome == 'stopped' and not game.wrong, 'the time with the window minimized does not count', seen(bot, game)


def popup_before_the_claim():
    broken, met = [], 0
    for at in range(2, 40):
        def each(g):
            if g.looks == at and g.world.screen == 'request' and not g.times('request card'):
                g.world.screen, g.replaced = 'levelup', True
        bot, game = start('request card', None, each, finished('request card'), limit=60.0)
        met += getattr(game, 'replaced', False)
        if bot.outcome != 'stopped' or bot.requests != 1 or game.wrong:
            broken.append(f'{at}: {seen(bot, game)}')
    yield not broken and met > 5, f'request card: a level-up popup at any of {met} pictures before the tap, still claimed', \
        '; '.join(broken[:2])


def reward_banner():
    def banner(secs):
        def react(g, name):
            if name != 'request card':
                return False
            claim(g.world)
            g.hidden, g.world.under = ('request', g.clock.now), 'request'
            return True

        def each(g):
            if g.hidden and g.hidden_secs() >= secs:
                g.show()
        return react, each
    bot, game = start('request card', *banner(14.0), finished('request card'))
    yield (bot.outcome == 'stopped' and bot.requests == 1 and len(game.times('close')) == 2 and not game.wrong
           and not bot.cfg.request_day), 'reward banner for 14 s, the tap under it ignored: waits, claimed once', seen(bot, game)
    react, each = banner(9.0)

    def closes(g, name):
        g.world.closes_under = True
        return react(g, name)
    bot, game = start('request card', closes, each, finished('request card'))
    taps = game.taps
    yield (bot.outcome == 'stopped' and bot.requests == 1 and [name for name, _ in taps] == ['request', 'request card', 'close']
           and taps[2][1] - taps[1][1] < 2.0 and not bot.cfg.request_day and bot.cooling('request') and not game.wrong), \
        'reward banner for 9 s: the popup is closed under it at once, no day stored', seen(bot, game)
    bot, game = start('request card', *banner(ENDLESS))
    yield (bot.outcome == 'failed' and t('err_unknown_popup') in bot.result and not game.wrong
           and len(game.times('close')) == 1
           and forge.UNKNOWN_WAIT <= game.hidden_secs() < forge.ANSWER_WAIT + forge.UNKNOWN_WAIT + 3.0), 'reward banner for good', seen(bot, game)


def shimmering_cards():
    bot, game = play(dict(dots=(200, 359), complete=True, shimmer=True), goal=finished('request card'))
    taps = game.taps
    yield (bot.outcome == 'stopped' and bot.requests == 1 and [name for name, _ in taps][:2] == ['request', 'request card']
           and taps[1][1] - taps[0][1] < forge.PANEL_HOLD + 0.6 and not game.wrong), \
        'request card: the picture shimmers, the dots stand: tapped after the dots stood still', seen(bot, game)

    def slides(g):
        if g.world.screen == 'request' and g.world.dots and not g.times('request card'):
            opened = g.clock.now - g.times('request')[0]
            g.world.dots = (int(200 + max(0.0, 2.0 - opened) * 100),)
    bot, game = play(dict(dots=(200,), complete=True, shimmer=True), None, slides, finished('request card'))
    taps = game.taps
    yield (bot.outcome == 'stopped' and bot.requests == 1 and taps[1][1] - taps[0][1] >= 1.9 + forge.PANEL_HOLD and not game.wrong), \
        'request card: the dots still slide: no tap before they stand', seen(bot, game)


def mission_glow():
    def pulses(g):
        g.world.glow = not g.times('mission') and (g.clock.now - g.began) % 1.6 < 0.2
    bot, game = play(dict(glow=True), None, pulses, finished('mission'))
    yield bot.missions == 1 and len(game.times('mission')) == 1 and game.times('mission')[0] - game.began < 3.0 and not game.wrong, \
        'mission: the glow pulses, claimed on a later pulse', seen(bot, game)

    def claimed(g, name):
        if name == 'mission':
            next_mission(g.world)
            g.world.glow, g.world.fever = len(g.times('mission')) < 2, 'full'
        return name == 'mission'
    bot, game = play(dict(glow=True), claimed, None, finished('fever'))
    names, at = [name for name, _ in game.taps], [when for _, when in game.taps]
    yield (names[:3] == ['mission', 'fever', 'mission'] and at[1] - at[0] < 2.0
           and forge.MISSION_SETTLE <= at[2] - at[0] < forge.MISSION_SETTLE + 1.5 and not game.wrong), \
        'mission: after a claim other work goes on, the next Mission waits', seen(bot, game)


def stored_messages():
    paths = sorted(glob.glob(os.path.join(os.path.dirname(_common.TOOL), 'calib', 'game_common', '*', 'connection_error_*_960x540.png')))
    for path in paths:
        img = steam_window.imread(path).astype(int)
        name = os.path.basename(path)
        dx, dy = forge.SPREAD['connection']
        x, y = RECONNECT_AT
        box = img[y - dy:y + dy + 1, x - dx:x + dx + 1]
        yield box.max() < 60 and (box[..., 0] - box[..., 2]).min() >= 15, f'{name}: the tap place is an empty part of the message', f'{box.max()}'
        if 'retry' not in name:
            yield steam_window.connection_error(img.astype(np.uint8)), f'{name}: known as the connection message', ''


def standard():
    values = (forge.TAPS, forge.ANSWER_WAIT, forge.UNKNOWN_WAIT, forge.CONNECTION_WAIT, forge.CONNECTION_TAP_EVERY)
    yield values == (3, 2.5, 60.0, 60.0, 5.0), 'the common values', values


def written(bot):
    with open(bot.logfile, encoding='utf-8') as f:
        return [re.fullmatch(r'\d\d:\d\d:\d\d\.\d{3} \[([A-Z]+)\] (\S.*)', line).groups() for line in f.read().splitlines()]


def traces(bot):
    return [text for level, text in written(bot) if level == 'TRACE']


def fresh(play_it):
    """A log file of its own: the name has seconds only, and runs on the fake clock share one."""
    taken = os.path.join(_common.LOGS, 'taken')
    real, forge.ForgeBot.__init__ = forge.ForgeBot.__init__, lambda self, *a, **k: (
        real(self, *a, **k), setattr(self, 'logfile', f'{taken}_{fresh.runs}.log'))[0]
    fresh.runs += 1
    try:
        return play_it()
    finally:
        forge.ForgeBot.__init__ = real


fresh.runs = 0


def first_tap_after_a_sale():
    for delay in (0.0, 2.0):
        def react(g, name):
            if name == 'sell all':
                g.sold_at = g.clock.now
            return name == 'sell all'

        def each(g):
            if g.world.screen == 'storage' and g.clock.now - getattr(g, 'sold_at', math.inf) >= delay:
                sell(g.world)
        bot, game = play(dict(count=300, money=1), react, each, lambda g: bool(g.times('upgrade')))
        gap = game.times('upgrade')[0] - game.times('sell all')[0] - delay if game.times('upgrade') else 0.0
        yield (bot.sold == 1 and len(game.times('sell all')) == 1 and forge.SALE_SETTLE <= gap <= forge.SALE_SETTLE + 0.5), \
            f'the first tap after a sale waits from the moment the forge shows (storage closes after {delay:.0f} s)', f'{gap:.2f} {seen(bot, game)}'


def log_of_a_failure():
    bot, game = fresh(lambda: start('storage', ignore('storage', 99)))
    lines, text = written(bot), traces(bot)
    order = [r'tap storage \(668, 468\) try 1/3 picture=\d+ ms: sent', r'no answer to storage in 2\.[5-9] s, try 1/3, too few pictures kept to tell if it moves',
             r'tap storage .* try 3/3 ', r'no answer to storage in 2\.[5-9] s, try 3/3, ', r'\[diag\] storage_not_open frame=960x540',
             r'stop at forge\.py:\d+ \w+ < forge\.py:\d+ \w+ < ', r'end: result=failed code=err_no_effect after=\d+s warnings=0 errors=1 sold=0 ']
    at = [next((i for i, line in enumerate(text) if re.match(want, line)), -1) for want in order]
    yield -1 not in at and at == sorted(at) and at[-1] == len(text) - 1, 'log: a failure stop, its lines in order, the end last', f'{at} {text}'
    yield (lines[-1][1].startswith('end: ') and [level for level, _ in lines].count('ERROR') == 1), 'log: one error line', lines
    yield not any(re.search('tap ignored|click ', line) for line in text), 'log: says what was seen, not a cause', text


def log_in_vietnamese():
    foreign = []
    i18n.set_language('vi')
    try:
        for step in STEPS:
            for react, goal in ((None, finished(step)), (ignore(step, 99), None)):
                bot, game = fresh(lambda: start(step, react, None, goal))
                foreign += [line for line in traces(bot) if not line.isascii() or line.startswith('trace failed')]
    finally:
        i18n.set_language('en')
    yield not foreign, 'log: trace lines are English in a Vietnamese run, none failed', foreign[:5]


def log_of_a_crash():
    def react(g, name):
        raise KeyError('popup_close')
    bot, game = fresh(lambda: start('storage', react))
    text = traces(bot)
    yield (bot.outcome == 'failed' and any(re.match(r"stack KeyError: 'popup_close' \| test_waits\.py:\d+ react < ", line) for line in text)
           and re.match('end: result=failed code=KeyError ', text[-1])), 'log: a crash keeps its stack', text


def log_of_sales():
    def goal(g):
        return g.world.screen == 'main' and len(g.times('sell all')) == 1 and g.clock.now - g.taps[-1][1] > 30.0
    bot, game = fresh(lambda: start('storage', None, None, goal))
    text = traces(bot)
    yield (bot.sold == 1 and any(re.match(r'sale: before=300 after=0 expected=less screen=main \d+\.\d s after the last tap: proven by the number$', line)
                                 for line in text)
           and any(re.match(r'screen storage \d+ ms after storage$', line) for line in text)), 'log: a sale says before, after and the proof', text
    levels = [level for level, _ in game.shown]
    idle = [level for level, line in game.shown if line == t('log_idle', secs='5')]
    yield ('win' in levels and idle == ['info'] and ('step', t('log_storage_at', n=300, limit=30)) in game.shown
           and text[-1].startswith('end: result=stopped code=stopped ') and ' warnings=1 errors=0 sold=1 ' in text[-1]), \
        'log: routine lines are steps, idle is shown once after work', game.shown

    def unread(g, name):
        if name == 'sell all':
            sell(g.world)
            g.world.count = None
        return name == 'sell all'
    bot, game = fresh(lambda: start('storage', unread, None, goal))
    text = traces(bot)
    yield (bot.sold == 1 and any('after=unread' in line and 'not proven' in line for line in text)), \
        'log: a sale whose number cannot be read afterwards says so', text


def log_of_idling():
    def goal(g):
        return g.clock.now - g.began > 120.0

    def each(g):
        g.world.count = None if g.clock.now - g.began < 60.0 else 12
    bot, game = fresh(lambda: play({}, None, each, goal))
    idle = [line for line in traces(bot) if line.startswith('nothing to do: ')]
    yield (len(idle) == 2 and idle[0].startswith('nothing to do: storage=unread sell_at=30 full=no fever=no mission=no request=no upgrade=no dots=0/4')
           and re.search(r'storage=12/380 .* \| the state before was seen \d\d times$', idle[1])), \
        'log: idle says what was read, and only when it changes', idle

    def tired(g):
        g.world.fever, g.world.tired = 'full', g.clock.now - g.began < 60.0
    bot, game = fresh(lambda: play({}, None, tired, goal))
    text = traces(bot)
    yield (sum('Artena is tired, waiting: stamina=12 ' in line for line in text) == 1 and len(text) < 30
           and any(re.match(r'waited [56]\d\.\d s for Artena to rest$', line) for line in text)), 'log: a tired Artena is one line, not one per look', text


def log_of_a_gap():
    def setup(bot):
        real = bot.win.capture
        began = bot.win.clock.now

        def capture():
            img = real()
            return None if 10.0 < bot.win.clock.now - began < 14.0 else img
        bot.win.capture = capture
    bot, game = fresh(lambda: play({}, None, None, lambda g: g.clock.now - g.began > 30.0, setup))
    text = traces(bot)
    yield (sum(line.startswith('no picture: minimized=False ') for line in text) == 1
           and any(re.match(r'picture back after [34]\.\d s$', line) for line in text)), 'log: pictures missing for a while', text


def frozen_capture():
    def run_frozen(auto_restore, resume_to=None, idle=False):
        woke, resets = [], []
        began = [None]
        frozen_img, resumed = [None], [False]

        def setup(bot):
            g = bot.win
            began[0] = g.clock.now
            g.CAN_FREEZE_CAPTURE = True
            g.capture_blocked = lambda: 'occluded'
            g.reset_capture = lambda: resets.append(g.clock.now)
            g.wake_no_focus = lambda: woke.append(g.clock.now) or True
            real = g.capture

            def capture():
                if idle:
                    if frozen_img[0] is None:
                        frozen_img[0] = real()
                    if not woke:
                        g.clock.now += PICTURE_SECS
                        return frozen_img[0]
                    return real()
                if g.taps and not resumed[0]:
                    if frozen_img[0] is None:
                        frozen_img[0] = real()
                    if resume_to is not None and woke:
                        resumed[0] = True
                        g.world.screen = resume_to
                        return real()
                    g.clock.now += PICTURE_SECS
                    return frozen_img[0]
                return real()
            g.capture = capture

        world = {} if idle else {'count': 300}
        react = None if idle else ignore('storage', 99)
        goal = (lambda g: g.clock.now - began[0] > 40.0) if idle else None
        bot, game = fresh(lambda: play(world, react, None, goal, setup, auto_restore=auto_restore,
                                       sell=not idle, fever=False, missions=False,
                                       claim_requests=False, upgrade=False, challenge=False))
        return bot, game, woke, resets

    bot, game, woke, resets = run_frozen(auto_restore=False)
    end_line = open(bot.logfile, encoding='utf-8').read().splitlines()[-1]
    yield (bot.outcome == 'failed' and 'code=err_picture_frozen' in end_line
           and len(game.taps) == 1 and resets and not woke), \
        'frozen after Storage tap (auto_restore=False): 1 tap, resets capture, err_picture_frozen', \
        (end_line, len(game.taps), woke, resets)

    bot, game, woke, resets = run_frozen(auto_restore=True, resume_to='storage')
    yield (bool(woke) and len([n for n, _ in game.taps if n == 'storage']) == 1
           and any(t('log_auto_woke') in line for line in open(bot.logfile, encoding='utf-8'))), \
        'frozen after Storage tap (auto_restore=True): wakes without focus, no blind retap', \
        (bot.outcome, game.taps, woke)

    bot, game, woke, resets = run_frozen(auto_restore=True, idle=True)
    yield (len(woke) == 1 and len(resets) >= 1), \
        'frozen in main idle loop (auto_restore=True): wakes once after 15 s', (woke, resets)


def main():
    checks = [*standard(), *ignored_taps(), *late_success(), *hidden_screens(), *hidden_for_good(),
              *interrupted_taps(), *message_at_every_picture(), *dead_connection(), *long_rest_after_a_hidden_picture(), *first_stop_under_the_spinner(), *spinner_before_a_repeated_tap(), *panel_that_settles_after_the_spinner(), *two_losses(), *rests_after_a_loss(),
              *one_picture_like_the_message(), *message_gone_before_the_tap(), *answer_that_never_comes(), *button_missing_for_one_picture(),
              *popup_that_comes_back(), *popups_in_a_row(), *popup_that_always_comes_back(), *result_popup_back_for_a_moment(),
              *challenge_cut_by_a_loss(), *fight_without_an_end(), *spending(), *stop_before_a_tap(), *stop_inside_the_emulator_click(),
              *waiting_in_the_main_loop(), *popup_before_the_claim(), *reward_banner(), *shimmering_cards(), *mission_glow(), *first_tap_after_a_sale(),
              *stored_messages(), *log_of_a_failure(), *log_in_vietnamese(), *log_of_a_crash(), *log_of_sales(), *log_of_idling(), *log_of_a_gap(),
              *frozen_capture()]
    return _common.report([(name, passed, detail) for passed, name, detail in checks])


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
