"""Màn vừa hiện còn mờ dần sáng: RepeatBot không quyết định từ một ảnh duy nhất (đội Story Team đủ tướng, game tự sang
bàn kế, tên bàn đã vào). Game giả, đồng hồ giả chỉ chạy khi tool chờ; không đụng tới game thật.

python tests/test_fade_in.py
"""
from __future__ import annotations

import os
import sys
import time

import _common  # noqa: E402
import arb  # noqa: E402
import i18n  # noqa: E402

i18n.set_language('vi')
from arb import CALIB, RepeatBot, Settings, load_frame  # noqa: E402
from build_assets import GAME_COMMON_CALIB  # noqa: E402

import cv2  # noqa: E402
import numpy as np  # noqa: E402

BS = os.path.join(CALIB, 'epic_seven_1.0.1053')
STAGE_NAMES = ('stage_info_story_background_battling_cleared', 'stage_info_dark', 'stage_info_story_scroll_cleared')
STAGE_DIM, TEAM_DIM = 0.75, 0.72
AGAIN = 0.25


def frame(name, folder=BS):
    return load_frame(os.path.join(folder, f'{name}_960x540.png'))


def dimmed(img, light):
    return (img * light).astype(np.uint8)


def load_pictures():
    stages = [frame(name) for name in STAGE_NAMES]
    found = {'ready': frame('ready_story_background_battling_cleared'), 'result': frame('result_story'),
             'empty': frame('ready_story_team'), 'gone': frame('battle_auto_on', GAME_COMMON_CALIB),
             'popup': frame('friendship_level_up')}
    missing = [name for name, img in [*zip(STAGE_NAMES, stages), *found.items()] if img is None]
    if missing:
        return None, missing
    x0, y0, x1, y1 = arb.STAGE_TITLE_REGION
    for i, source in enumerate(stages):
        stage = stages[0].copy()
        stage[y0:y1, x0:x1] = source[y0:y1, x0:x1]
        found[f'stage{i}'], found[f'stage{i} dim'] = stage, dimmed(stage, STAGE_DIM)
    full = found['empty'].copy()
    cv2.rectangle(full, (130, 180), (500, 410), (40, 40, 40), -1)
    found['full'], found['full dim'] = full, dimmed(full, TEAM_DIM)
    return found, []


class RememberingVision(arb.Vision):
    def __init__(self):
        super().__init__()
        self.seen = {}

    def screen(self, img):
        key = id(img)
        if key not in self.seen:
            self.seen[key] = super().screen(img)
        return self.seen[key]

    def is_screen(self, img, state):
        key = id(img), state
        if key not in self.seen:
            self.seen[key] = super().is_screen(img, state)
        return self.seen[key]


class SteppedClock:
    def __init__(self):
        self.now = time.time()

    def time(self):
        return self.now

    monotonic = perf_counter = time

    def sleep(self, secs):
        self.now += secs


class SteppedStop:
    def __init__(self, clock, press_at_again=0):
        self.clock = clock
        self.press_at_again = press_at_again
        self.again = 0
        self.pressed = False

    def is_set(self):
        return self.pressed

    def set(self):
        self.pressed = True

    def wait(self, secs):
        if secs == AGAIN:
            self.again += 1
            if self.again == self.press_at_again:
                self.pressed = True
        if not self.pressed:
            self.clock.sleep(secs)
        return self.pressed


class FakeGame:
    BATTLE_SECS = 2.0
    last_capture_ms = 0.0

    def __init__(self, clock, shows=None, screen='stage', stages=len(STAGE_NAMES), moves_on=False, emulator=False,
                 dead_ready_taps=0, flicker=False, pointer=None, player_taps_at=None):
        self.clock, self.shows, self.stages, self.moves_on, self.via_adb = clock, shows or {}, stages, moves_on, emulator
        self.dead_ready_taps, self.flicker, self.pointer = dead_ready_taps, flicker, pointer
        self.player_taps_at = player_taps_at
        self.stage, self.visits, self.looks = 0, -1, 0
        self.taps, self.tap_times = [], []
        self.last = None
        self.show(screen)

    def show(self, screen):
        self.screen, self.since = screen, self.clock.now
        if screen in ('stage', 'team'):
            self.visits += 1

    def prepare(self):
        return None

    def alive(self):
        return True

    def minimized(self):
        return False

    def content_width(self):
        return 1280

    def cursor_on_game(self):
        return self.pointer(self.clock.now) if self.pointer else None

    def light(self):
        if self.flicker:
            return 'dim' if self.looks % 2 else 'bright'
        shown = self.clock.now - self.since
        return next((look for until, look in self.shows.get(self.visits, ()) if shown < until - 1e-6), 'bright')

    def picture(self):
        if self.player_taps_at and self.visits == 0 and self.clock.now - self.since >= self.player_taps_at:
            self.player_taps_at = None
            self.show({'stage': 'ready', 'team': 'battle'}[self.screen])
        if self.screen == 'battle' and self.clock.now - self.since >= self.BATTLE_SECS:
            self.show('result')
        if self.screen == 'battle':
            return 'gone'
        if self.screen not in ('stage', 'team'):
            return self.screen
        light = self.light()
        if light in ('gone', 'empty', 'popup'):
            return light
        return (f'stage{self.stage}' if self.screen == 'stage' else 'full') + (' dim' if light == 'dim' else '')

    def capture(self):
        self.looks += 1
        self.last = self.picture()
        return PICTURES[self.last]

    def press_start_as_player(self):
        self.show('battle')

    def click(self, bx, by, hold=0):
        if self.last == 'gone':
            raise AssertionError('tap on an unknown screen')
        point = bx, by
        self.tap_times.append(self.clock.now)
        if self.last == 'popup':
            if point != VISION.tap_close_point(PICTURES['popup']):
                raise AssertionError(f'unexpected tap {point} on the popup')
            self.taps.append('Close')
            self.show(self.screen)
        elif self.screen == 'stage' and point == arb.NEXT_STAGE_BTN:
            self.taps.append(f'Next {self.stage}')
            if self.stage + 1 < self.stages:
                self.stage += 1
                self.show('stage')
        elif self.screen == 'stage' and point == arb.STAGE_READY:
            self.taps.append(f'Ready {self.stage}')
            if self.dead_ready_taps:
                self.dead_ready_taps -= 1
            else:
                self.show('ready')
        elif self.screen in ('ready', 'team') and point == arb.START_BTN:
            self.taps.append('Start')
            self.show('battle')
        elif self.screen == 'result' and point == arb.RESULT_CONFIRM:
            self.taps.append('Confirm')
            if self.moves_on:
                self.stage += 1
            self.show('stage')
        else:
            raise AssertionError(f'unexpected tap {point} on {self.screen}')


def play(runs=2, mode='story', press_stop_at=0, on_update=None, **game):
    clock = SteppedClock()
    real_time, arb.time = arb.time, clock
    try:
        win = FakeGame(clock, **game)
        bot = RepeatBot(win, Settings(runs=runs, mode=mode), on_log=lambda m, _l: None, vision=VISION,
                        on_update=(lambda b: on_update(b, win)) if on_update else None)
        bot._stop = SteppedStop(clock, press_stop_at)
        bot._run()
    finally:
        arb.time = real_time
    return bot, win


def stage_taps(win):
    return [tap for tap in win.taps if tap not in ('Start', 'Confirm')]


def picture_checks():
    checks = []
    for i in range(len(STAGE_NAMES)):
        bright, dim = PICTURES[f'stage{i}'], PICTURES[f'stage{i} dim']
        diff = np.abs(arb.stage_title_gray(bright) - arb.stage_title_gray(dim)).mean()
        checks.append((f'ảnh mờ của bàn {i} vẫn là màn thông tin bàn, tên bàn khác ảnh sáng',
                       VISION.screen(bright) == VISION.screen(dim) == 'stage' and diff > arb.STAGE_CHANGED_DIFF,
                       f'{diff:.1f}'))
    looks = {name: (VISION.screen(PICTURES[name]), VISION.ready_state(PICTURES[name]),
                    VISION.story_team_has_empty(PICTURES[name])) for name in ('full', 'full dim', 'empty')}
    checks.append(('ảnh Story Team: đủ tướng, đủ tướng còn mờ, thiếu tướng',
                   looks == {'full': ('story_team', 'ready', False), 'full dim': ('story_team', 'covered', False),
                             'empty': ('story_team', 'ready', True)}, looks))
    popup = VISION.screen(PICTURES['popup']), VISION.is_screen(PICTURES['popup'], 'stage')
    checks.append(('ảnh popup "Tap to close": không phải màn thông tin bàn', popup == ('tap_close', False), popup))
    return checks


def team_looks(names, press_stop_at=0):
    clock = SteppedClock()
    names = iter(names)
    taken = []

    def capture():
        taken.append(next(names))
        return PICTURES[taken[-1]]

    real_time, arb.time = arb.time, clock
    try:
        win = FakeGame(clock)
        win.capture = capture
        bot = RepeatBot(win, Settings(), on_log=lambda m, _l: None, vision=VISION)
        bot._stop = SteppedStop(clock, press_stop_at)
        started = clock.now
        try:
            ready = bot._story_team_ready(win.capture())
        except arb.StopRequested:
            ready = 'stopped'
    finally:
        arb.time = real_time
    return ready, len(taken), round(clock.now - started, 2)


def team_checks():
    full, dim, empty, gone = 'full', 'full dim', 'empty', 'gone'
    more = [full] * 6
    cases = [
        ('đủ tướng, sáng ngay: hai ảnh như cũ', [full, full], (True, 2, 0.25)),
        ('đủ tướng, mờ 1 ảnh', [dim, full, full], (True, 3, 0.5)),
        ('đủ tướng, mờ 2 ảnh', [dim, dim, full, full], (True, 4, 0.75)),
        ('mờ 3 ảnh: tin là chưa đủ', [dim, dim, dim, *more], (False, 3, 0.5)),
        ('mờ ở ảnh thứ hai', [full, dim, full, full], (True, 4, 0.75)),
        ('lúc đủ lúc không: nhiều nhất 4 ảnh', [full, dim, full, dim, *more], (False, 4, 0.75)),
        ('thiếu tướng thật', [empty, empty, empty, *more], (False, 1, 0.0)),
        ('thiếu tướng ở ảnh đầu, các ảnh sau trông như đủ', [empty, full, full], (False, 1, 0.0)),
        ('thiếu tướng ở hai ảnh đầu, các ảnh sau trông như đủ', [empty, empty, full, full], (False, 1, 0.0)),
        ('thiếu tướng ở ảnh thứ hai, các ảnh sau trông như đủ', [full, empty, full, full], (False, 2, 0.25)),
        ('mờ rồi thấy thiếu tướng', [dim, empty, full, full], (False, 2, 0.25)),
        ('thiếu tướng rồi rời màn', [empty, gone, *more], (False, 1, 0.0)),
        ('rời màn sau ảnh thứ nhất', [dim, gone, *more], (False, 2, 0.25)),
        ('rời màn sau ảnh thứ hai', [dim, dim, gone, *more], (False, 3, 0.5)),
        ('rời màn sau ảnh thứ ba', [dim, dim, full, gone, *more], (False, 4, 0.75)),
        ('rời màn khi đã đủ tướng', [full, gone, *more], (False, 2, 0.25)),
    ]
    checks = []
    for name, pictures, want in cases:
        got = team_looks(pictures)
        checks.append((f'Story Team, {name}', got == want, got))
    for wait in (1, 2, 3):
        got = team_looks([dim, dim, full, *more], press_stop_at=wait)
        want = ('stopped', wait, round(AGAIN * (wait - 1), 2))
        checks.append((f'Story Team, bấm Dừng ở lần chờ thứ {wait}', got == want, got))
    return checks


def team_in_the_loop_checks():
    waits = []

    def player_starts(bot, win):
        if bot.waiting and bot.waiting_reason == 'story_team':
            waits.append(list(win.taps))
            win.press_start_as_player()

    bot, win = play(runs=1, screen='team', shows={0: [(0.2, 'dim')]}, on_update=player_starts)
    checks = [('đội đủ tướng, màn còn mờ: tự bấm Start, không gọi người chơi',
               bot.outcome == 'done' and win.taps == ['Start', 'Confirm'] and not waits, (win.taps, len(waits)))]
    waits.clear()
    bot, win = play(runs=1, screen='team', shows={0: [(60.0, 'empty')]}, on_update=player_starts)
    checks.append(('đội thiếu tướng: chờ người chơi, tool không bấm Start',
                   bot.outcome == 'done' and win.taps == ['Confirm'] and len(waits) == 1, (win.taps, len(waits))))
    for empty_secs in (0.1, 1.0):
        bot, win = play(runs=1, screen='team', shows={0: [(empty_secs, 'empty')]}, player_taps_at=empty_secs + 5.0)
        got = win.taps, bot.outcome, bot.runs_done
        checks.append((f'thấy ô trống {empty_secs} s, người chơi xếp đủ rồi 5 s sau tự bấm Start: tool không bấm Start, '
                       'trận vẫn được tính', got == (['Confirm'], 'done', 1), got))
    return checks


def stage_checks(emulator):
    on = 'giả lập' if emulator else 'Steam'
    first_look = 0.08 if emulator else 0.0
    checks = []

    def check(name, want_taps, want_again, want_outcome='done', **game):
        bot, win = play(emulator=emulator, **game)
        got = stage_taps(win), bot._stop.again, bot.outcome
        checks.append((f'{on}, {name}', got == (want_taps, want_again, want_outcome), got))

    two = ['Ready 0', 'Next 0', 'Ready 1']
    three = [*two, 'Next 1', 'Ready 2']
    check('màn sáng ngay: không chờ thêm', three, 0, runs=3)
    check('bàn cũ còn mờ sau trận: vẫn chuyển bàn kế', two, 1, shows={1: [(0.1, 'dim')]})
    check('game tự sang bàn mới: Ready ngay ở bàn đó', ['Ready 0', 'Ready 1'], 1, moves_on=True)
    check('game tự sang bàn mới, màn còn mờ', ['Ready 0', 'Ready 1'], 1, moves_on=True, shows={1: [(0.1, 'dim')]})
    check('rời màn ở lần đọc thứ hai: quay lại vẫn chuyển bàn kế', two, 1, shows={1: [(0.1, 'dim'), (1.5, 'gone')]})
    check('bàn đầu còn mờ khi bắt đầu', two, 1, shows={0: [(0.05, 'dim')]})
    check('bàn mới còn mờ sau khi chuyển', three, 1, runs=3, shows={2: [(0.4, 'dim')]})
    check('rời màn khi đang chờ tên bàn rõ: chưa bấm Ready, quay lại mới bấm', two, 1,
          shows={0: [(0.05, 'dim'), (0.1, 'bright'), (1.5, 'gone')]})
    check('game bỏ qua cú Ready đầu: bấm lại như cũ dù màn mờ', ['Ready 0', *two], 0, dead_ready_taps=1,
          shows={0: [(1.0, 'bright'), (4.0, 'dim')]})
    check('hết chương, bàn cuối còn mờ sau trận: dừng, không đánh lại', ['Ready 0', *['Next 0'] * arb.TAPS], 1, stages=1,
          shows={1: [(0.1, 'dim')]})
    check('chạy từ màn Ready, bàn cuối còn mờ sau trận: dừng, không đánh lại', ['Next 0'] * arb.TAPS, 1, runs=3,
          screen='ready', stages=1, shows={0: [(0.1, 'dim')]})
    check('chạy từ màn Ready, rời màn khi chờ đọc lại tên bàn: quay lại vẫn chuyển bàn kế', ['Next 0', 'Ready 1'], 2,
          screen='ready', shows={0: [(first_look + 0.05, 'bright'), (1.5, 'gone')]})
    check('chạy từ màn Ready, popup hiện khi chờ đọc lại tên bàn: đóng popup rồi chuyển bàn kế',
          ['Close', 'Next 0', 'Ready 1'], 2, screen='ready',
          shows={0: [(first_look + 0.05, 'bright'), (60.0, 'popup')]})
    check('người chơi tự bấm Ready, màn mờ dần khi tool chờ tên bàn rõ: sau trận vẫn chuyển bàn kế',
          ['Next 0', 'Ready 1'], 1, shows={0: [(0.05, 'bright'), (0.3, 'dim')]}, player_taps_at=0.3)
    check('lặp bàn: không so tên bàn', ['Ready 0', 'Ready 0'], 0, mode='repeat',
          shows={0: [(0.05, 'dim')], 1: [(0.1, 'dim')]})
    check('tên bàn không bao giờ yên: khác nhau 3 lần thì vẫn bấm Ready', ['Ready 0'], 2, runs=1, flicker=True)
    check('bấm Dừng khi chờ đọc lại tên bàn', ['Ready 0'], 1, 'stopped', press_stop_at=1, shows={1: [(0.1, 'dim')]})
    check('bấm Dừng khi chờ tên bàn rõ', [], 1, 'stopped', press_stop_at=1, shows={0: [(0.05, 'dim')]})
    return checks


def entered_title_checks():
    first, dim = 'stage0', 'stage0 dim'
    cases = [
        ('popup hiện khi chờ tên bàn rõ: chưa bấm, giữ tên trên ảnh đầu', [first, dim, 'popup'], [], first),
        ('màn mờ dần đi khi chờ tên bàn rõ: chưa bấm, giữ tên trên ảnh đầu', [first, dim, 'gone'], [], first),
        ('màn mờ rồi sáng: bấm, lấy tên trên ảnh được phép bấm', [dim, first, first, 'ready'], ['Ready 0'], first),
    ]
    checks = []
    for name, pictures, want_taps, want_title in cases:
        clock, names = SteppedClock(), iter(pictures)
        real_time, arb.time = arb.time, clock
        try:
            win = FakeGame(clock)
            win.capture = lambda: PICTURES[next(names)]
            bot = RepeatBot(win, Settings(mode='story'), on_log=lambda m, _l: None, vision=VISION)
            bot._stop = SteppedStop(clock)
            title = bot.enter_stage(win.capture())
        finally:
            arb.time = real_time
        got = win.taps, bool(np.array_equal(title, arb.stage_title_gray(PICTURES[want_title])))
        checks.append((f'tên bàn đã vào, {name}', got == (want_taps, True), got))
    return checks


def pointer_check():
    started = []

    def pointer(now):
        started[:] = started or [now]
        spent = now - started[0]
        return None if spent < 0.2 else (500 + int(min(spent, 0.6) * 100), 300)

    _, win = play(runs=1, shows={0: [(0.05, 'dim')]}, pointer=pointer)
    at = win.tap_times[0] - started[0]
    return [('người chơi rê chuột lúc tool chờ tên bàn rõ: chờ chuột yên 1 giây rồi mới bấm',
             win.taps[0] == 'Ready 0' and at >= 0.6 + arb.POINTER_STILL - 0.05, f'{at:.2f} s')]


PICTURES, MISSING = load_pictures()
VISION = RememberingVision()


def main():
    if MISSING:
        print(f'  (bỏ qua: không có ảnh {", ".join(MISSING)})')
        return True
    return _common.report([*picture_checks(), *team_checks(), *team_in_the_loop_checks(), *stage_checks(emulator=False),
                           *stage_checks(emulator=True), *entered_title_checks(), *pointer_check()])


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
