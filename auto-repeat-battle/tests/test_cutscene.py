import os
import sys
import threading
import time

import _common  # noqa: F401
import arb
import i18n
import numpy as np
from _common import report
from build_assets import NATIVE

import adb_game
import maatouch
import steam_window

i18n.set_language('vi')
CALIB = os.path.join(arb.ROOT, 'calib', NATIVE)


def frame(name):
    return arb.load_frame(os.path.join(CALIB, name))


STAGE, HINT, RING = frame('stage_ready_960x540.png'), frame('cutscene_hint_1920x1080.png'), frame('cutscene_ring_1920x1080.png')
HINT_WIDE, RING_WIDE = frame('cutscene_hint_1600x720.png'), frame('cutscene_ring_1600x720.png')
READY, SKIP_ASK = frame('ready_960x540.png'), arb.load_frame(os.path.join(
    os.path.dirname(arb.ROOT), 'calib', 'game_common', NATIVE, 'skip_popup_story_960x540.png'))
FIGHT, STORY = (arb.load_frame(os.path.join(os.path.dirname(arb.ROOT), 'calib', 'game_common', NATIVE, f'{name}_960x540.png'))
                for name in ('battle_auto_on', 'story_dialog_skip'))
STAGE2 = STAGE.copy()
x0, y0, x1, y1 = arb.STAGE_TITLE_REGION
STAGE2[y0:y1, x0:x1] = 240
VIDEO = RING.copy()
VIDEO[:170, 480:620] = VIDEO[200:370, 480:620]
OTHER_ASK = SKIP_ASK.copy()
x0, y0, x1, y1 = arb.SKIP_TEXT_REGION
OTHER_ASK[y0:y1, x0:x1] = OTHER_ASK[y0, x0]


class Game:
    """A stage whose Ready opens `scene`. The video answers only from the 2nd touch on and ends after `fills` s of hold."""
    last_capture_ms = 0.0

    def __init__(self, scene='video', marks=True, fills=0.4, after=STAGE2, battle='video', fight=0.0):
        self.scene, self.marks, self.fills, self.after, self.battle, self.fight = scene, marks, fills, after, battle, fight
        self.state, self.touches, self.taps, self.holds, self.tick = 'stage', 0, [], [], 0
        self.down_at, self.on_hold = None, None

    def alive(self):
        return True

    def minimized(self):
        return False

    def cursor_on_game(self):
        return None

    def content_width(self):
        return 1280

    def capture(self):
        if self.down_at and self.touches > 2 and self.marks and self.state == 'video':
            if time.time() - self.down_at >= self.fills:
                self.state = 'after'
        self.tick += 1
        if self.state == 'fight' and time.time() >= self.fight_ends:
            self.state = 'video'
        if self.state == 'video':
            if self.down_at and self.touches > 2 and self.marks:
                return RING.copy()
            shown = self.marks and self.touches >= 2
            return HINT.copy() if shown else np.roll(VIDEO, 40 * self.tick, axis=1)
        return {'stage': STAGE, 'still': VIDEO, 'after': self.after, 'ask': OTHER_ASK, 'ready': READY,
                'fight': FIGHT, 'talk': STORY, 'confirm': SKIP_ASK}[self.state].copy()

    def click(self, bx, by, hold=0, before_down=None):
        if before_down:
            before_down()
        self.taps.append((self.state, bx, by))
        if self.state in ('stage', 'after'):
            self.state = self.scene
            self.touches = 0
        elif self.state == 'ready':
            self.state, self.fight_ends = self.battle, time.time() + self.fight
        elif self.state in ('talk', 'confirm'):
            self.state = {'talk': 'confirm', 'confirm': 'video'}[self.state]
        elif self.state == 'video':
            self.touches += 1

    def press(self, bx, by, secs, done, before_down=None):
        before_down()
        self.touches += 1
        self.down_at = start = time.time()
        if self.on_hold:
            self.on_hold()
        try:
            while time.time() - start < secs and not done():
                time.sleep(0.02)
        finally:
            self.down_at = None
            self.holds.append((bx, by, time.time() - start))

    def blind(self):
        return [(x, y) for state, x, y in self.taps if state in ('video', 'still', 'ask')]


def run(game, secs=8.0, until=None, **cfg):
    logs = []
    bot = arb.RepeatBot(game, arb.Settings(**{'runs': 0, 'mode': 'story', **cfg}), on_log=lambda m, _l: logs.append(m))
    bot.start()
    end = time.time() + secs
    while bot.thread.is_alive() and time.time() < end and not (until and until()):
        time.sleep(0.02)
    bot.stop()
    bot.thread.join(5)
    return bot, logs


def near(point, target, spread):
    return all(abs(a - b) <= s for a, b, s in zip(point, target, spread))


def cutscene_cases():
    v = arb.Vision()
    shown = (HINT, RING, HINT_WIDE, RING_WIDE)
    marks = [v.cutscene_marks(im) for im in (*shown, VIDEO, STAGE, READY, SKIP_ASK)]
    yield (all(v.is_cutscene(im) for im in shown)
           and not any(v.is_cutscene(im) for im in (VIDEO, STAGE, READY, SKIP_ASK)), 'marks', marks)
    yield [v.screen(im) for im in (*shown, VIDEO)] == [None] * 5, 'a cutscene is no known screen', ''

    game = Game()
    bot, logs = run(game, until=lambda: len(game.holds) >= 1 and game.state == 'video' and len(game.taps) > 3)
    yield (len(game.blind()) >= 2 and len(game.holds) == 1 and game.holds[0][:2] == arb.CUTSCENE_PRESS
           and game.holds[0][2] < arb.CUTSCENE_HOLD and any('Cutscene' in m for m in logs)), 'two taps, one hold', (game.taps, game.holds)
    yield any('bàn tiếp theo' in m for m in logs), 'a stage that is only a cutscene counts as done', logs[-3:]

    game = Game()
    run(game, until=lambda: bool(game.holds), tap_offset=True)
    yield (len(game.blind()) == 2 and all(near(p, arb.CUTSCENE_TAP, arb.CUTSCENE_TAP_SPREAD) for p in game.blind())), \
        'random offset stays in the empty spot', game.blind()

    game = Game(marks=False)
    bot, logs = run(game)
    yield (len(game.blind()) == arb.TAPS and not game.holds and bot.outcome == 'failed' and 'không nhận ra màn hình' in bot.result), \
        'no mark: 3 taps, no hold, the unknown limit still ends the run', (game.blind(), game.holds, bot.result)

    game = Game(scene='still')
    bot, _ = run(game)
    yield not game.blind() and not game.holds and bot.outcome == 'failed', 'a still picture is never touched', game.taps

    game = Game()
    game.state = 'ready'
    bot, _ = run(game, secs=2.5)
    yield not game.blind() and not game.holds and bot.outcome == 'stopped', 'a battle that still loads is not touched', (game.taps, bot.result)

    yield ([v.battle_hud(im) for im in (FIGHT, VIDEO, HINT, RING, STAGE, READY, STORY, SKIP_ASK)] == [True] + [False] * 7), \
        'Chat and Pause show only in a fight', ''
    for battle, fight in (('fight', 1.5), ('talk', 0.0)):
        game = Game(battle=battle, fight=fight)
        game.state = 'ready'
        bot, logs = run(game, until=lambda: game.state == 'after')
        yield len(game.blind()) == 2 and len(game.holds) == 1 and game.state == 'after', f'a film in a battle, after: {battle}', \
            (game.taps, game.holds, bot.result)
    game = Game(battle='fight', fight=60.0)
    game.state = 'ready'
    run(game, secs=3.0)
    yield [s for s, *_ in game.taps] == ['ready'] and not game.holds, 'a fight is never touched', (game.taps, game.holds)

    game = Game(fills=60.0)
    bot = None

    def stop_soon():
        threading.Timer(0.3, lambda: bots[0].stop()).start()
    bots = []
    start = arb.RepeatBot.start
    arb.RepeatBot.start = lambda self: (bots.append(self), start(self))
    try:
        game.on_hold = stop_soon
        bot, _ = run(game)
    finally:
        arb.RepeatBot.start = start
    yield (len(game.holds) == 1 and game.holds[0][2] < 1.0 and bot.outcome == 'stopped'), 'Stop lifts the finger', (game.holds, bot.result)

    game = Game(fills=60.0)
    bot, _ = run(game, secs=40.0)
    yield len(game.holds) == arb.TAPS and bot.outcome == 'failed', 'a video that never ends: at most 3 holds', (game.holds, bot.result)

    game = Game(scene='ask')
    bot, _ = run(game)
    yield (v.screen(OTHER_ASK) == 'story_skip' and not game.blind() and 'cửa sổ lạ' in bot.result), \
        'Cancel / Confirm of another question is not confirmed', (game.taps, bot.result)


class Sock:
    def __init__(self):
        self.sent = []

    def sendall(self, data):
        self.sent.append(data)


def touch_cases():
    def maa():
        touch = maatouch.MaaTouch.__new__(maatouch.MaaTouch)
        touch._sock, touch._lock, touch.size, touch._check = Sock(), threading.Lock(), (1920, 1080), lambda: None
        return touch, lambda: [d.split()[0] for d in touch._sock.sent]

    def steam():
        win, sent = steam_window.GameWindow.__new__(steam_window.GameWindow), []
        win._to_client = lambda x, y: (int(x), int(y))
        win._post = lambda msg, w, lp: sent.append(msg)
        c = steam_window.win32con
        return win, lambda: [{c.WM_LBUTTONDOWN: b'd', c.WM_LBUTTONUP: b'u'}[m] for m in sent if m != c.WM_MOUSEMOVE]

    def boom():
        raise ValueError('picture failed')

    for make in (maa, steam):
        touch, sent = make()
        t0 = time.monotonic()
        touch.press(480, 270, 0.3, lambda: False)
        yield sent() == [b'd', b'u'] and 0.3 <= time.monotonic() - t0 < 0.6, f'{make.__name__}: holds for the whole time', sent()
        touch, sent = make()
        t0 = time.monotonic()
        touch.press(480, 270, 5.0, lambda: True)
        yield sent() == [b'd', b'u'] and time.monotonic() - t0 < 0.5, f'{make.__name__}: lifts when done', sent()
        touch, sent = make()
        try:
            touch.press(480, 270, 5.0, boom)
            raised = False
        except ValueError:
            raised = True
        yield raised and sent() == [b'd', b'u'], f'{make.__name__}: lifts after an error', sent()
        touch, sent = make()
        try:
            touch.press(480, 270, 5.0, lambda: True, before_down=boom)
        except ValueError:
            pass
        yield sent() == [], f'{make.__name__}: a refused hold sends nothing', sent()

    class Dead:
        error = adb_game.TouchNotSent

        def press(self, *a):
            raise self.error('gone')

        def close(self):
            pass
    for error, want in ((adb_game.TouchNotSent, ['swipe 960 540 960 540 3500']), (adb_game.AdbError, [])):
        game, sent = adb_game.AdbGame(), []
        game.size, game.touch, game.touch_tried = (1920, 1080), Dead(), True
        game.touch.error = error
        game._input = lambda args, before_send=None: sent.append(args)
        game.press(480, 270, 3.5, lambda: False)
        yield sent == want, f'emulator, {error.__name__}: {"plain adb holds" if want else "never sent twice"}', sent


def main():
    if any(im is None for im in (STAGE, HINT, RING, HINT_WIDE, RING_WIDE, READY, SKIP_ASK)):
        print('  (skipped: no calib pictures)')
        return True
    saved = {k: getattr(arb, k) for k in ('CUTSCENE_AFTER', 'CUTSCENE_MARK_WAIT', 'CUTSCENE_HOLD', 'UNKNOWN_WAIT', 'ANSWER_WAIT',
                                         'CUTSCENE_BATTLE_AFTER')}
    arb.CUTSCENE_AFTER, arb.CUTSCENE_MARK_WAIT, arb.CUTSCENE_HOLD, arb.UNKNOWN_WAIT, arb.ANSWER_WAIT = 0.5, 0.3, 1.0, 4.0, 0.6
    arb.CUTSCENE_BATTLE_AFTER = (0.5, 1.0, 5.0)
    try:
        return report([(name, ok, detail) for cases in (touch_cases, cutscene_cases) for ok, name, detail in cases()])
    finally:
        for k, val in saved.items():
            setattr(arb, k, val)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
