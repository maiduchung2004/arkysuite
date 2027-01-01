import glob
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import _common  # noqa: F401
import arb
import i18n
import numpy as np
from _common import report
from build_assets import ALL_NATIVE_SIZES, NATIVE

i18n.set_language('vi')
CALIB = os.path.join(arb.ROOT, 'calib', NATIVE)
BOB = 4


def frame(name):
    return arb.load_frame(os.path.join(CALIB, name))


def frames(state, sizes=ALL_NATIVE_SIZES):
    return [(z, im) for z, im in ((z, frame(f'{state}_{z}.png')) for z in sizes) if im is not None]


def bobbing(img, by):
    """The same line of talk with its "▼" a few pixels nearer the middle of its way, as in the next picture."""
    up = by if arb.Vision().talk_arrow(img) > 520 else -by
    x0, y0, x1, y1 = arb.shift_reg((466, 515, 494, arb.BASE_H if up > 0 else 536), arb.layout(img)[1], img.shape[1])
    out = img.copy()
    out[y0 - up:y1 - up, x0:x1] = img[y0:y1, x0:x1]
    return out


class Game:
    """`steps`: state -> the state after a tap on it. Pictures of `talk` states move their "▼"."""
    last_capture_ms = 0.0

    def __init__(self, pictures, first, steps, still=()):
        self.pictures, self.state, self.steps, self.still = pictures, first, steps, still
        self.taps, self.tick = [], 0
        self.moved = {k: bobbing(im, BOB) for k, im in pictures.items() if k.startswith('talk') and k not in still}

    def alive(self):
        return True

    def minimized(self):
        return False

    def cursor_on_game(self):
        return None

    def content_width(self):
        return 1280

    def capture(self):
        self.tick += 1
        return (self.moved if self.state in self.moved and self.tick % 2 else self.pictures)[self.state].copy()

    def click(self, bx, by, hold=0, before_down=None):
        if before_down:
            before_down()
        self.taps.append((self.state, bx, by))
        to = self.steps.get(self.state, self.state)
        self.state = to(bx, by) if callable(to) else to


def run(game, until, secs=12.0):
    logs = []
    bot = arb.RepeatBot(game, arb.Settings(runs=0, mode='story', tap_offset=False), on_log=lambda m, _l: logs.append(m))
    bot.start()
    end = time.time() + secs
    while bot.thread.is_alive() and time.time() < end and not until():
        time.sleep(0.02)
    bot.stop()
    bot.thread.join(5)
    return bot, logs


def vision_cases():
    v = arb.Vision()
    wants = {'friendly_4way': ('friendly_dir', True, False), 'friendly_3way': ('friendly_dir', True, False),
             'friendly_2way': ('friendly_dir', True, False), 'friendly_4way_talked': ('friendly_dir', False, False),
             'friendly_dead_end': ('friendly_dir', False, False),
             'new_ally_talk': (None, False, True), 'new_ally': ('new_ally', False, False)}
    for state, want in wants.items():
        pics = [(os.path.basename(p), arb.load_frame(p)) for p in sorted(glob.glob(os.path.join(CALIB, f'{state}_[0-9]*.png')))]
        got = {n: (v.screen(im), v.npc_bubble(im) is not None, v.talk_arrow(im) is not None) for n, im in pics}
        yield pics and all(g == want for g in got.values()), f'{state}: {len(pics)} sizes', {n: g for n, g in got.items() if g != want}
    lit = [(z, im, v.npc_bubble(im)) for s in ('friendly_4way', 'friendly_3way', 'friendly_2way') for z, im in frames(s)]
    bad = [z for z, im, (x, y) in lit if im[y - 7:y + 7, x - 11:x + 11].mean() < 200]
    yield not bad, 'the tap point is inside the bubble', bad
    bad = [z for z, im in frames('new_ally') if not v.is_screen(im, 'new_ally') or any(
        v.is_screen((im * dim).astype(np.uint8), 'new_ally') for dim in (0.3, 0.5))]
    yield not bad, 'a dimmed Confirm is not tapped', bad

    def taken(path):
        im = arb.load_frame(path)
        return v.talk_arrow(im) is not None or v.is_screen(im, 'new_ally')
    paths = [p for p in glob.glob(os.path.join(CALIB, '*.png')) if not os.path.basename(p).startswith('new_ally')]
    with ThreadPoolExecutor(4) as pool:
        others = [os.path.basename(p) for p, bad in zip(paths, pool.map(taken, paths)) if bad]
    yield not others, 'no other picture has the arrow or the Confirm', others


def npc_cases():
    for z in ('960x540', '1440x1080', '2400x1080'):
        lit, done, dead = (frame(f'{s}_{z}.png') for s in ('friendly_4way', 'friendly_4way_talked', 'friendly_dead_end'))
        v = arb.Vision()
        bubble = v.npc_bubble(lit)

        def first(bx, by):
            return 'done' if abs(bx - bubble[0]) <= 20 and abs(by - bubble[1]) <= 12 else 'lit'
        game = Game({'lit': lit, 'done': done, 'end': dead}, 'lit', {'lit': first, 'done': 'end'})
        # The fake answers the talk with the same junction, so leave it through another known screen.
        game.pictures['skip'] = frame(f'rank_up_{z}.png')
        game.steps = {'lit': lambda bx, by: 'skip' if first(bx, by) == 'done' else 'lit', 'skip': 'done', 'done': 'end'}
        bot, logs = run(game, lambda: game.state == 'end')
        yield ([s for s, *_ in game.taps] == ['lit', 'skip', 'done'] and any('NPC' in m for m in logs)), \
            f'{z}: talks first, then takes the red way', (game.taps, logs[-3:])

    lit = frame('friendly_4way_960x540.png')
    game = Game({'lit': lit, 'skip': frame('rank_up_960x540.png')}, 'lit', {'lit': 'skip', 'skip': 'lit'})
    run(game, lambda: len(game.taps) >= 3)
    v = arb.Vision()
    yield (len(game.taps) >= 3 and max(abs(a - b) for a, b in zip(game.taps[2][1:], v.friendly_dir(lit)[1])) <= 12), \
        'a bubble that stays lit is tapped once per junction', game.taps


def talk_cases():
    for z in ('960x540', '1440x1080', '2400x1080'):
        talk, ally, end = frame(f'new_ally_talk_{z}.png'), frame(f'new_ally_{z}.png'), frame(f'tap_close_{z}.png')
        second = talk.copy()
        x0, y0, x1, y1 = arb.shift_reg(arb.TALK_LINE_REGION, arb.layout(talk)[1], talk.shape[1])
        second[y0:y1, x0:x1] = np.fliplr(talk[y0:y1, x0:x1])
        game = Game({'rank': frame(f'rank_up_{z}.png'), 'talk': talk, 'talk2': second, 'ally': ally, 'end': end}, 'rank',
                    {'rank': 'talk', 'talk': 'talk2', 'talk2': 'ally', 'ally': 'end'})
        # A run never starts on a line of talk, so it comes after a known screen.
        game.state = 'end'
        game.steps['end'] = 'rank'
        _, logs = run(game, lambda: len(game.taps) >= 5 and game.state == 'end')
        yield [s for s, *_ in game.taps][:5] == ['end', 'rank', 'talk', 'talk2', 'ally'], \
            f'{z}: two lines of talk, then Confirm', (game.taps, logs[-4:])

    talk = frame('new_ally_talk_960x540.png')
    pics = {'rank': frame('rank_up_960x540.png'), 'talk': talk, 'end': frame('tap_close_960x540.png')}
    game = Game(dict(pics), 'end', {'end': 'rank', 'rank': 'talk'}, still=('talk',))
    bot, _ = run(game, lambda: False)
    yield ([s for s, *_ in game.taps] == ['end', 'rank'] and bot.outcome == 'failed'), 'a mark that does not move is not tapped', \
        (game.taps, bot.result)
    game = Game(dict(pics), 'end', {'end': 'rank', 'rank': 'talk'})
    bot, _ = run(game, lambda: False)
    yield ([s for s, *_ in game.taps] == ['end', 'rank'] + ['talk'] * arb.TAPS and bot.outcome == 'failed'), \
        'no answer: stops after 3 taps', (game.taps, bot.result)


def main():
    if frame('new_ally_960x540.png') is None:
        print('  (skipped: no calib pictures)')
        return True
    saved = {k: getattr(arb, k) for k in ('UNKNOWN_WAIT', 'ANSWER_WAIT')}
    arb.UNKNOWN_WAIT, arb.ANSWER_WAIT = 2.5, 0.8
    try:
        return report([(name, bool(ok), detail) for cases in (vision_cases, npc_cases, talk_cases) for ok, name, detail in cases()])
    finally:
        for k, val in saved.items():
            setattr(arb, k, val)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
