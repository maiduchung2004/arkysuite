"""Expected waits and tap counts come from specs/WAITS.md.
The fake clock advances only while the tool waits."""
from __future__ import annotations

import itertools
import os
import re
import sys
from types import SimpleNamespace

import _common  # noqa: E402
import adb_game  # noqa: E402
import arb  # noqa: E402
import i18n  # noqa: E402
import run_waits  # noqa: E402

i18n.set_language('vi')
import numpy as np  # noqa: E402
import win32con  # noqa: E402
from arb import RepeatBot, Settings  # noqa: E402
from steam_window import LOADING_TIPS_Y  # noqa: E402
from test_fade_in import SteppedClock, SteppedStop  # noqa: E402

BATTLE_SECS = 3.0
LOG_LINE = re.compile(r'\d\d:\d\d:\d\d\.\d{3} \[(INFO|BUY|WARN|ERROR|DONE|STEP|TRACE)\] \S.*')
RUN_NUMBERS = itertools.count(1)
CLOSE_AT = (480, 480)
AUTO_AT = (845, 30)
AFTER = {'ready': 'battle', 'clear': 'result', 'result': 'try_again', 'try_again': 'ready', 'tap_close': 'try_again'}
PLACES = {arb.PE_CANCEL: 'Cancel', arb.PE_LEIF_OPTION: 'Leif', arb.PE_BUY: 'Buy', arb.CONNECTION_TAP: 'Reconnect',
          arb.STAGE_READY: 'Ready'}


class FakeVision:
    auto_seen = 0.95, 0.9

    def __init__(self, game):
        self.game = game

    def screen(self, _img):
        return None if self.game.screen in ('battle', 'unknown', 'frozen') else self.game.screen

    def is_screen(self, img, state):
        return self.screen(img) == state

    def is_cutscene(self, _img):
        return False

    def battle_hud(self, _img):
        return True

    def no_button(self, img):
        return False

    def talk_arrow(self, _img):
        return None

    def npc_bubble(self, _img):
        return None

    def energy_popup_state(self, img):
        screen = self.screen(img)
        return screen if screen in ('energy_popup', 'covered') else None

    def owned_leif(self, _img):
        return np.full((16, 155), 100 * self.game.bought, np.uint8)

    same_number = staticmethod(arb.Vision.same_number)
    changed_px = staticmethod(arb.Vision.changed_px)

    def is_connection_error(self, img):
        return self.screen(img) == 'connection' and not self.game.message_flees

    def energy_popup(self, _img):
        chosen, other = (210, 50) if self.game.leif_selected else (50, 210)
        return arb.EnergyPopup(0.95, 0.95, chosen, other)

    def tap_close_point(self, _img):
        return CLOSE_AT[0], CLOSE_AT[1] - self.game.popup_shift

    def battle_auto_off_point(self, _img):
        return AUTO_AT if self.game.auto_off and self.game.screen in ('battle', 'frozen') else None

    def story_team_has_empty(self, _img):
        return True

    def stage_cleared_score(self, _img):
        return getattr(self.game, 'stage_cleared_score', 0.95)

    def story_team_yellow(self, _img):
        return 900

    def diagnose(self, _img):
        return ''


class FakeGame:
    """`react(game, tap)` changes the screen on a tap; `later(game)` changes it over time, before each capture."""
    last_capture_ms = 0.0
    via_adb = False

    def __init__(self, clock, screen, react=None, later=None):
        self.clock, self.screen, self.react, self.later = clock, screen, react, later
        self.leif_selected, self.popup_shift, self.stage, self.minimized_until = True, 0, 0, 0.0
        self.taps = []
        self.looks = 0
        self.battle_since, self.battle_secs = 0.0, BATTLE_SECS
        self.bought = 0
        self.open, self.auto_off, self.message_flees, self.spins = True, False, False, False

    def prepare(self):
        return None

    def alive(self):
        return self.open

    def minimized(self):
        return self.clock.now < self.minimized_until

    def content_width(self):
        return 1280

    def cursor_on_game(self):
        return None

    def capture(self):
        self.looks += 1
        if self.later and self.looks > 1:
            self.later(self)
        if self.screen == 'battle' and self.clock.now - self.battle_since >= self.battle_secs:
            self.screen = 'clear'
        img = np.zeros((540, 960, 3), np.uint8)
        x0, y0, x1, y1 = arb.STAGE_TITLE_REGION
        img[y0:y1, x0:x1] = 40 * self.stage
        if self.screen in ('battle', 'unknown'):
            img[200:300, 200:300] = self.looks % 2 * 255
        if self.spins:
            for top in LOADING_TIPS_Y:
                img[top:top + 13, 474:487] = 255
        return img

    def pointer_moves(self):
        pass

    def click(self, bx, by, hold=0, before_down=None):
        self.pointer_moves()
        if before_down:
            before_down()
        name = PLACES.get((bx, by), self.screen) if self.screen in ('energy_popup', 'connection', 'stage') else self.screen
        self.taps.append((name, self.clock.now))
        if self.react and self.react(self, name):
            return
        self.go(AFTER.get(self.screen, self.screen))

    def go(self, screen):
        self.screen = screen
        self.battle_since = self.clock.now

    def times(self, name):
        return [at for tap, at in self.taps if tap == name]


def play(screen='ready', react=None, later=None, prepare=None, on_update=None, **cfg):
    clock = SteppedClock()
    real_time, arb.time, run_waits.time = arb.time, clock, clock
    logs = []
    try:
        win = FakeGame(clock, screen, react, later)
        if prepare:
            prepare(win)
        bot = RepeatBot(win, Settings(**{'runs': 1, **cfg}), on_log=lambda m, _l: logs.append(m), vision=FakeVision(win))
        bot._stop = SteppedStop(clock)
        bot.logfile = os.path.join(_common.LOGS, f'run_{next(RUN_NUMBERS)}.log')
        win.bot = bot
        began = clock.now
        bot._run()
    finally:
        arb.time = run_waits.time = real_time
    return bot, win, logs, clock.now - began


def apart(times, secs=arb.ANSWER_WAIT, slack=0.8):
    return all(secs <= b - a < secs + slack for a, b in zip(times, times[1:]))


def ignore(name, times):
    def react(game, tap):
        return tap == name and len(game.times(name)) <= times
    return react


def repeated_taps():
    for name in ('ready', 'clear', 'result', 'tap_close', 'try_again'):
        for ignored in range(arb.TAPS):
            start = name if name in ('tap_close', 'try_again') else 'ready'
            bot, win, _logs, _secs = play(start, ignore(name, ignored), runs=2 if name == 'try_again' else 1)
            times = win.times(name)[:ignored + 1]
            yield bot.outcome == 'done' and len(times) == ignored + 1 and apart(times), f'{name}: {ignored} lần bấm không ăn', bot.result
        bot, win, _logs, _secs = play(start, ignore(name, 99))
        times = win.times(name)
        yield (bot.outcome == 'failed' and len(times) == arb.TAPS and apart([*times, win.clock.now]),
               f'{name}: không phản ứng thì dừng sau 3 lần', bot.result)


def late_success():
    for name in ('ready', 'clear', 'tap_close'):
        def later(game):
            times = game.times(name)
            if game.screen == name and len(times) == arb.TAPS and game.clock.now - times[-1] >= arb.ANSWER_WAIT - 0.3:
                game.go(AFTER[name])
        bot, win, _logs, _secs = play('tap_close' if name == 'tap_close' else 'ready', ignore(name, 99), later)
        yield bot.outcome == 'done' and len(win.times(name)) == arb.TAPS, f'{name}: rời đi muộn sau lần bấm cuối là xong', bot.result


def popup_chain():
    def react(game, tap):
        if tap == 'tap_close' and len(game.times(tap)) < 5:
            game.popup_shift = 60 - game.popup_shift
            return True
    bot, win, logs, _secs = play('tap_close', react)
    closed = sum('Đã đóng một popup' in m for m in logs)
    yield bot.outcome == 'done' and len(win.times('tap_close')) == 5 and closed == 5, '5 popup nối tiếp ở hai chỗ', f'{closed} {bot.result}'
    bot, win, logs, _secs = play('tap_close', ignore('tap_close', 99))
    yield not any('Đã đóng một popup' in m for m in logs), 'popup không đóng thì không báo đã đóng', bot.result


def buying(works_at=1, busy=None, busy_secs=0.0, back='ready', later=None, **cfg):
    def react(game, tap):
        if tap == 'Buy':
            n = len(game.times('Buy'))
            if n == works_at:
                game.go('ready')
            elif busy and n == 1:
                game.go(busy)
        elif tap not in ('Leif', 'Cancel'):
            return False
        return True

    def wait(game):
        bought = game.times('Buy')
        if busy and len(bought) == 1 and game.screen == busy and game.clock.now - bought[0] >= busy_secs:
            game.go(back)
        if later:
            later(game, bought)
    return play('energy_popup', react, wait, buy_energy_with_leif=True, **cfg)


def unproven(logs):
    return sum('Chưa rõ lần mua cuối' in m for m in logs) == 1


def purchases():
    for works_at in range(1, arb.TAPS + 1):
        bot, win, logs, _secs = buying(works_at)
        times = win.times('Buy')
        yield (bot.outcome == 'done' and bot.leif_used == 1 and not unproven(logs) and len(times) == works_at and apart(times),
               f'mua được ở lần bấm {works_at}', f'leif={bot.leif_used} {bot.result}')
    bot, win, logs, _secs = buying(99)
    times = win.times('Buy')
    yield (bot.outcome == 'failed' and 'không chạy tiếp như dự kiến' in bot.result and bot.leif_used == 0 and unproven(logs)
           and len(times) == arb.TAPS == len(win.taps) and apart([*times, win.clock.now])), 'popup không phản ứng', bot.result
    for busy, secs in (('covered', 13.0), ('unknown', 40.0), ('connection', 40.0)):
        for back in ('ready', 'energy_popup'):
            bot, win, _logs, _secs = buying(2, busy, secs, back)
            times = win.times('Buy')
            reconnects = len(win.times('Reconnect'))
            yield (bot.outcome == 'done' and bot.leif_used == 1 and len(times) == (1 if back == 'ready' else 2)
                   and apart(times, secs + arb.ANSWER_WAIT) and reconnects == (8 if busy == 'connection' else 0),
                   f'{busy} {secs:.0f} giây rồi {back}', f'{len(times)} lần Buy, {reconnects} lần kết nối lại, {bot.result}')
    for busy, limit in (('covered', arb.UNKNOWN_WAIT), ('unknown', arb.UNKNOWN_WAIT), ('connection', arb.UNKNOWN_WAIT)):
        bot, win, _logs, _secs = buying(99, busy, 1e9)
        waited = win.clock.now - win.times('Buy')[0]
        yield (bot.outcome == 'failed' and bot.leif_used == 0 and len(win.times('Buy')) == 1 and limit <= waited < limit + 0.8,
               f'{busy} mãi', f'{waited:.1f} giây, {bot.result}')

    def other_choice(game, bought):
        if bought:
            game.leif_selected = False
    bot, win, _logs, _secs = buying(99, later=other_choice)
    yield bot.outcome == 'failed' and len(win.taps) == 1, 'ô chọn đổi sang Skystone thì không bấm lại', bot.result

    def stop(game, bought):
        if bought and game.clock.now - bought[0] >= 2.0:
            game.bot.stop()
    bot, win, logs, _secs = buying(99, later=stop)
    yield bot.outcome == 'stopped' and len(win.taps) == 1 and unproven(logs), 'bấm Dừng thì không bấm lại', bot.result

    def close_game(game, bought):
        if bought and game.clock.now - bought[0] >= 2.0:
            game.open = False
    bot, win, logs, _secs = buying(99, later=close_game)
    yield bot.outcome == 'failed' and len(win.taps) == 1 and unproven(logs), 'game đóng sau khi bấm Buy', bot.result

    for nth in (1, 2):
        def tap_reports_an_error(game, tap):
            if len(game.times(tap)) == nth:
                raise adb_game.AdbError('input tap')
            return True
        bot, win, logs, _secs = play('energy_popup', tap_reports_an_error, buy_energy_with_leif=True)
        yield bot.outcome == 'failed' and len(win.times('Buy')) == nth and unproven(logs), f'lần bấm Buy thứ {nth} báo lỗi', bot.result

    owned = np.full((16, 155), 40, np.uint8)
    for changed_px, same in ((2, True), (3, False)):
        other = owned.copy()
        other[4, 100:100 + changed_px] = 100
        yield arb.Vision.same_number(owned, other) == same, f'số Leif khác {changed_px} điểm ảnh', ''

    for closes_after, outcome in ((8.0, 'done'), (1e9, 'failed')):
        def number_changes(game, bought):
            if bought and game.clock.now - bought[0] >= 2.0:
                game.bought = 1
            if bought and game.screen == 'energy_popup' and game.clock.now - bought[0] >= closes_after:
                game.go('ready')
        bot, win, logs, _secs = buying(99, later=number_changes)
        yield (bot.outcome == outcome and len(win.times('Buy')) == 1 and unproven(logs) == (outcome == 'failed'),
               f'số Leif đã đổi thì không bấm lại, {outcome}', bot.result)

    bot, win, _logs, _secs = buying(99, max_minutes=0.04)
    yield bot.outcome == 'failed' and len(win.taps) == 1, 'hết thời gian thì không bấm lại', bot.result

    def minimize(game, bought):
        if len(bought) == 1 and not game.minimized_until and game.clock.now - bought[0] >= 2.0:
            game.minimized_until = game.clock.now + 100.0
    bot, win, _logs, _secs = buying(2, 'covered', 110.0, later=minimize, auto_restore=False)
    yield bot.outcome == 'done' and bot.leif_used == 1 and len(win.times('Buy')) == 1, 'thu nhỏ cửa sổ sau khi bấm Buy', bot.result


def stop_in_click(button, nth, when, run):
    """Runs `run()` and presses Stop inside the nth click() on `button`: while it takes its picture (`capture`),
    recognises it, or moves the pointer to the button (`pointer_moves`)."""
    real, calls = RepeatBot.click, []

    def click(bot, point, check, what, **kw):
        calls.append(what)
        if what != button or calls.count(button) != nth or when == 'never':
            return real(bot, point, check, what, **kw)
        if when == 'recognition':
            return real(bot, point, lambda im: bot.stop() or check(im), what, **kw)
        step = getattr(bot.win, when)
        setattr(bot.win, when, lambda: bot.stop() or step())
        try:
            return real(bot, point, check, what, **kw)
        finally:
            setattr(bot.win, when, step)
    RepeatBot.click = click
    try:
        return run()
    finally:
        RepeatBot.click = real


def stop_before_a_tap():
    bot, win, logs, _secs = stop_in_click('Buy', 1, 'never', buying)
    yield (bot.outcome == 'done' and bot.leif_used == len(win.times('Buy')) == 1 and not unproven(logs),
           'không bấm Dừng thì mua đúng một lần', bot.result)
    for when in ('capture', 'recognition', 'pointer_moves'):
        bot, win, logs, _secs = stop_in_click('Buy', 1, when, buying)
        yield (bot.outcome == 'stopped' and win.taps == [] and bot.leif_used == 0 and not unproven(logs),
               f'Dừng trước lần bấm Buy đầu ({when}): không bấm, không báo mua chưa rõ', f'{win.taps} {bot.result} {logs[-2:]}')
        bot, win, logs, _secs = stop_in_click('Buy', 2, when, lambda: buying(99))
        yield (bot.outcome == 'stopped' and len(win.taps) == 1 and bot.leif_used == 0 and unproven(logs),
               f'Dừng trước lần bấm Buy thứ hai ({when}): không bấm lại, vẫn báo mua chưa rõ', f'{win.taps} {bot.result}')
        for button, name, screen in (('Start', 'ready', 'ready'), ('Tap to close', 'tap_close', 'tap_close'),
                                     ('Leif option', 'Leif', 'energy_popup')):
            bot, win, _logs, _secs = stop_in_click(button, 1, when, lambda: play(
                screen, prepare=lambda g: setattr(g, 'leif_selected', False), buy_energy_with_leif=True))
            yield (bot.outcome == 'stopped' and win.times(name) == [],
                   f'Dừng trước cú bấm {button} ({when}): không bấm', f'{win.taps} {bot.result}')

    def stop_with_the_tap(game, tap):
        if tap == 'Buy':
            game.bot.stop()
            game.go('ready')
            return True
    bot, win, logs, _secs = play('energy_popup', stop_with_the_tap, buy_energy_with_leif=True)
    yield (bot.outcome == 'stopped' and len(win.taps) == 1 and unproven(logs),
           'Dừng khi Buy đã gửi: vẫn báo mua chưa rõ như trước', bot.result)


class SteamWindow(arb.GameWindow):
    """The real Steam click; its window messages go to a list. Presses Stop at message number `stop_at`."""
    alive = staticmethod(lambda: True)
    minimized = staticmethod(lambda: False)
    content_width = staticmethod(lambda: 1280)
    cursor_on_game = staticmethod(lambda: None)
    capture = staticmethod(lambda: np.zeros((540, 960, 3), np.uint8))

    def __init__(self, stop_at=None):
        self.sent, self.stop_at = [], stop_at

    def _to_client(self, bx, by):
        return int(bx), int(by)

    def _post(self, msg, *_):
        self.sent.append(msg)
        if len(self.sent) == self.stop_at:
            self.bot.stop()


def stop_inside_the_real_click():
    move, down, up = win32con.WM_MOUSEMOVE, win32con.WM_LBUTTONDOWN, win32con.WM_LBUTTONUP
    whole = [move, move, down, move, up]
    win = SteamWindow()
    win.click(10, 20)
    yield win.sent == whole, 'Steam: không có before_down thì cú bấm như cũ', win.sent
    for tap_delay in (False, True):
        for stop_at in (None, 1, 2):
            win, opened = SteamWindow(stop_at), []
            bot = win.bot = RepeatBot(win, Settings(runs=1, tap_delay=tap_delay, tap_offset=False), on_log=lambda *_: None,
                                      vision=object())
            bot.logfile = os.path.join(_common.LOGS, f'run_{next(RUN_NUMBERS)}.log')
            try:
                tapped = bot.click(arb.PE_BUY, lambda _im: True, 'Buy', on_send=lambda: opened.append(len(win.sent)))
            except arb.StopRequested:
                tapped = False
            yield ((tapped, win.sent, opened) == ((True, whole, [2]) if stop_at is None else (False, [move, move], [])),
                   f'Steam: Dừng ở lệnh thứ {stop_at} của cú bấm Buy (trễ ngẫu nhiên: {tap_delay})', f'{win.sent} {opened}')
            win.sent, win.stop_at = [], None
            win.click(10, 20)
            yield win.sent == whole, 'Steam: cú bấm sau đó vẫn đủ như thường', win.sent

    for stopped in (False, True):
        win, sent = arb.EmuWindow.__new__(arb.EmuWindow), []
        win.size, win.touch_tried = (960, 540), True
        win.touch = SimpleNamespace(tap=lambda _x, _y, _hold, before_down: (before_down(), sent.append('touch')))

        def before_down():
            sent.append('check')
            if stopped:
                raise arb.StopRequested
        try:
            win.click(10, 20, before_down=before_down)
        except arb.StopRequested:
            pass
        yield sent == (['check'] if stopped else ['check', 'touch']), f'giả lập: hỏi trước khi chạm (đã Dừng: {stopped})', sent


def popup_leaves_before_tap():
    for leaves_to, back_at in (('covered', 6.0), ('ready', None)):
        for selected in (True, False):
            def leave(game, bought):
                if bought or game.looks < 3:
                    return
                game.seen_at = getattr(game, 'seen_at', game.clock.now)
                away = game.clock.now - game.seen_at
                if game.screen == 'energy_popup' and not game.left:
                    game.screen, game.left = leaves_to, True
                elif back_at and game.screen == leaves_to and away >= back_at:
                    game.screen = 'energy_popup'

            def prepare(game):
                game.leif_selected, game.left = selected, False

            def react(game, tap):
                if tap == 'Leif':
                    game.leif_selected = True
                elif tap == 'Buy':
                    game.go('ready')
                return tap in ('Leif', 'Buy')
            bot, win, _logs, _secs = play('energy_popup', react, lambda g: leave(g, g.times('Buy')), prepare, buy_energy_with_leif=True)
            yield (bot.outcome == 'done' and win.left and bot.leif_used == len(win.times('Buy')) == (1 if back_at else 0),
                   f'popup thành {leaves_to} ngay trước cú bấm (Leif đang chọn: {selected})', bot.result)


def popup_buttons():
    for ignored in range(arb.TAPS):
        def react(game, tap):
            if tap == 'Leif' and len(game.times(tap)) > ignored:
                game.leif_selected = True
            elif tap == 'Buy':
                game.go('ready')
            return True
        bot, win, _logs, _secs = play('energy_popup', lambda g, tap: react(g, tap) if tap in ('Leif', 'Buy') else False,
                                      prepare=lambda g: setattr(g, 'leif_selected', False), buy_energy_with_leif=True)
        times = win.times('Leif')
        yield bot.outcome == 'done' and bot.leif_used == 1 and len(times) == ignored + 1 and apart(times), \
            f'ô Leif: {ignored} lần không ăn', bot.result
        bot, win, _logs, _secs = play('energy_popup', lambda g, tap: g.go('ready') or True if len(g.taps) > ignored else True)
        times = win.times('Cancel')
        yield bot.outcome == 'done' and len(times) == ignored + 1 and apart(times), f'Cancel: {ignored} lần không ăn', bot.result
    for back, cancels in (('energy_popup', 2), ('ready', 1)):
        def cancel_covers(game, _tap):
            game.go('covered' if len(game.taps) == 1 else 'ready')
            return True

        def uncover(game):
            if game.screen == 'covered' and game.clock.now - game.battle_since >= 2.0:
                game.go(back)
        bot, win, _logs, _secs = play('energy_popup', cancel_covers, uncover)
        yield bot.outcome == 'done' and len(win.taps) == cancels, f'Cancel rồi bị che 2 giây, sau đó {back}', bot.result
    bot, win, _logs, _secs = play('energy_popup', lambda _g, _tap: True, prepare=lambda g: setattr(g, 'leif_selected', False),
                                  buy_energy_with_leif=True)
    yield (bot.outcome == 'failed' and [name for name, _ in win.taps] == ['Leif'] * 3 + ['Cancel'] * 3), \
        'không chọn được Leif thì Cancel, không mua', bot.result


def busy_screens():
    def shows(screen, until, back):
        def later(game):
            began = game.bot.started.timestamp()
            if game.taps and game.taps[-1][0] != 'Reconnect':
                return
            game.screen = screen if game.clock.now - began < until else back if game.screen == screen else game.screen
        return later

    bot, win, _logs, _secs = play('ready', later=shows('covered', 59.0, 'ready'))
    yield bot.outcome == 'done', 'cửa sổ lạ 59 giây rồi mất: chạy tiếp', bot.result
    bot, win, _logs, secs = play('ready', later=shows('covered', 1e9, None))
    yield bot.outcome == 'failed' and 'quá 60 giây' in bot.result and not win.taps and 60.0 <= secs < 61.0, 'cửa sổ lạ không mất', f'{secs:.1f} giây'
    bot, win, _logs, secs = play('ready', later=shows('connection', 1e9, None))
    times = win.times('Reconnect')
    yield (bot.outcome == 'failed' and 'không kết nối lại' in bot.result and len(times) == 12 and apart(times, arb.CONNECTION_TAP_EVERY)
           and 60.0 <= secs < 61.0), 'mất kết nối mãi', f'{len(times)} lần, {secs:.1f} giây'
    bot, win, _logs, _secs = play('ready', later=shows('connection', 40.0, 'ready'))
    yield bot.outcome == 'done' and len(win.times('Reconnect')) == 8, 'mất kết nối 40 giây rồi có lại: chạy tiếp', bot.result
    for back in ('covered', 'unknown'):
        bot, win, _logs, secs = play('ready', later=shows('connection', 40.0, back))
        yield 'không kết nối lại' in bot.result and 60.0 <= secs < 61.0, f'mất kết nối rồi {back}', f'{secs:.1f} giây'


def connection_in_battle():
    def loses(plan):
        def later(game):
            started = game.times('ready')
            if not started or game.screen in ('clear', 'result', 'try_again'):
                return
            game.screen = plan(game.clock.now - started[0])
        return later

    def run(plan):
        return play('ready', lambda _g, tap: tap == 'Reconnect', loses(plan), prepare=lambda g: setattr(g, 'battle_secs', 100.0), auto_restore=False)

    back = i18n.t('log_reconnected')
    for lost in (3.0, 40.0, 58.0):
        bot, win, logs, secs = run(lambda at: 'connection' if 5.0 <= at < 5.0 + lost else 'battle')
        said = sum(back in m for m in logs)
        yield bot.outcome == 'done' and said == 1 and secs >= 100.0, f'trong trận: mất kết nối {lost:.0f} giây rồi đánh tiếp', bot.result
    bot, win, logs, secs = run(lambda at: 'connection' if 5.0 <= at < 15.0 else 'frozen' if at >= 15.0 else 'battle')
    yield 'không kết nối lại' in bot.result and 45.0 <= secs < 47.5, 'trong trận: thông báo mất, hình đứng yên', f'{secs:.1f} giây'
    bot, win, logs, secs = run(lambda at: 'connection' if 5.0 <= at < 8.0 or 70.0 <= at < 73.0 else 'battle')
    yield bot.outcome == 'done' and sum(back in m for m in logs) == 2, 'trong trận: hai lần mất kết nối ngắn', bot.result
    bot, win, logs, secs = run(lambda at: 'connection' if at >= 5.0 and (at - 5.0) % 18.0 < 4.0 else 'battle')
    yield ('không kết nối lại' in bot.result and 65.0 <= secs < 80.0 and not any(back in m for m in logs)), \
        'trong trận: thông báo mất 14 giây rồi hiện lại', f'{secs:.1f} giây'
    bot, win, logs, secs = run(lambda at: 'connection' if at >= 5.0 and (at - 5.0) % 20.5 < 4.0 else 'battle')
    yield bot.outcome == 'done' and sum(back in m for m in logs) >= 4, 'trong trận: thông báo mất 16,5 giây rồi hiện lại', bot.result

    for minimized in (0.0, 30.0):
        def lost_then_auto_off(at):
            game = playing[0]
            game.auto_off = at >= 5.0 and not game.times('battle')
            if minimized and at >= 10.0 and not game.minimized_until:
                game.minimized_until = game.clock.now + minimized
            return 'connection' if 5.0 <= at < 8.0 else 'battle'

        playing = []
        bot, win, logs, secs = play('ready', lambda _g, tap: tap in ('battle', 'Reconnect'), loses(lost_then_auto_off),
                                    auto_restore=False, auto_always_on=True,
                                    prepare=lambda g: (playing.append(g), setattr(g, 'battle_secs', 100.0)))
        tapped = [at - win.times('ready')[0] for at in win.times('battle')]
        yield (bot.outcome == 'done' and len(tapped) == 1 and 23.0 <= tapped[0] - minimized < 28.0 and sum(back in m for m in logs) == 1), \
            f'trong trận: AUTO chỉ bấm khi đã có lại kết nối (thu nhỏ {minimized:.0f} giây)', f'{tapped} {bot.result}'
    bot, win, logs, secs = run(lambda at: 'connection' if at >= 5.0 else 'battle')
    yield 'không kết nối lại' in bot.result and 65.0 <= secs < 67.0, 'trong trận: mất kết nối mãi', f'{secs:.1f} giây'


def dead_connection():
    for shown, covered, spins in ((0.05, 7.0, 0), (0.3, 7.0, 0), (1.0, 7.0, 0), (5.0, 7.0, 0), (1.0, 14.7, 0), (1.0, 8.0, 1), (5.0, 8.0, 1), (0.3, 15.5, None)):
        def later(game):
            tapped = game.times('Reconnect')
            if not tapped:
                game.screen = 'connection'
                game.lost_at = getattr(game, 'lost_at', game.clock.now)
            elif game.clock.now - tapped[-1] < shown + covered + 1.0:
                away = game.clock.now - tapped[-1]
                game.screen = ('tap_close' if spins is None else 'ready') if away < shown else ('unknown' if spins is None else 'covered') if away < shown + covered else 'connection'
                game.spins = spins and game.screen == 'covered'
                if game.clock.now - game.lost_at > 300.0:
                    game.bot.stop()
        bot, win, logs, _secs = play('ready', lambda _g, _tap: True, later, runs=5)
        lasted = win.clock.now - win.lost_at
        yield ('không kết nối lại' in bot.result and 60.0 <= lasted < 78.0 and apart(win.times('Reconnect'), arb.CONNECTION_TAP_EVERY, 12.0)), \
            f'mất kết nối hẳn, sau mỗi lần bấm Ready hiện {shown} giây rồi {"màn lạ" if spins is None else "vòng xoay" if spins else "màn tối"} {covered} giây', f'{lasted:.1f} giây, {bot.result}'

    bot, win, _logs, secs = play('ready', None, lambda g: g.go('connection'), prepare=lambda g: setattr(g, 'message_flees', True))
    yield 'không kết nối lại' in bot.result and 60.0 <= secs < 61.0 and not win.taps, 'thông báo luôn mất trước cú bấm: vẫn dừng', f'{secs:.1f} giây'

    for name in ('ready', 'try_again'):
        def loss_after_the_tap(game):
            at = game.clock.now - game.times(name)[0] if game.times(name) else 0.0
            back = game.times('Reconnect')
            game.screen = 'connection' if at >= 9.0 and not back else name
            game.spins = 1.0 <= at < 18.0 and (at < 9.0 or bool(back))
        bot, win, _logs, _secs = play(name, lambda _g, _tap: True, loss_after_the_tap)
        taps = win.times(name)
        yield len(taps) > 1 and len(win.times('Reconnect')) == 1 and taps[1] - taps[0] >= 18.0 + arb.ANSWER_WAIT, \
            f'{name}: vòng xoay, mất kết nối, bấm kết nối lại, vòng xoay đến giây 18 -> chờ đủ rồi mới bấm lại', win.taps[:4]

    def lost_before_and_after_the_team(game):
        at = game.clock.now - game.bot.started.timestamp()
        game.screen = 'connection' if at < 40.0 or at >= 346.0 else 'story_team' if at < 340.0 else 'battle'
    bot, win, _logs, secs = play('ready', lambda _g, _tap: True, lost_before_and_after_the_team)
    yield 'không kết nối lại' in bot.result and 406.0 <= secs < 408.0, 'hai lần mất kết nối, giữa là 300 giây xếp đội', f'{secs:.1f} giây'

    def one_false_picture(game):
        if game.screen in ('battle', 'connection'):
            blinks = game.clock.now - game.blinked_at >= 10.0
            game.screen = 'connection' if blinks else 'battle'
            if blinks:
                game.blinked_at = game.clock.now
    bot, win, logs, _secs = play('ready', None, one_false_picture, auto_restore=False,
                                 prepare=lambda g: (setattr(g, 'blinked_at', g.clock.now), setattr(g, 'battle_secs', 180.0)))
    yield (bot.outcome == 'done' and not win.times('Reconnect') and not any(i18n.t('log_connection_lost') in m for m in logs)), \
        'một ảnh thoáng giống thông báo mất kết nối, 10 giây một lần: không tính', bot.result


def battle_clock():
    def secs_said(logs):
        return [int(m.group(1)) for m in (re.search(r'Thắng trận .*\((-?\d+) giây\)', line) for line in logs) if m]

    def team_is_filled(game):
        if game.screen == 'story_team' and game.clock.now - game.bot.started.timestamp() >= 300.0:
            game.go('battle')

    def minimized_after_start(game):
        started = game.times('ready')
        if started and not game.minimized_until and game.clock.now - started[0] >= 0.3:
            game.minimized_until = game.clock.now + 200.0

    for start, later, away in (('story_team', team_is_filled, 300.0), ('ready', minimized_after_start, 200.0)):
        in_battle = 60.0 + (away if start == 'ready' else 0.0)
        bot, win, logs, _secs = play(start, None, later, lambda g: setattr(g, 'battle_secs', in_battle), auto_restore=False)
        said = secs_said(logs)
        yield bot.outcome == 'done' and len(said) == 1 and 55 <= said[0] <= 61, f'{start}: thời gian trận không tính lúc chờ', f'{said} {bot.result}'
        bot, win, logs, secs = play(start, None, later, lambda g: setattr(g, 'battle_secs', 1e9), auto_restore=False, battle_timeout_min=1.0)
        yield bot.outcome == 'failed' and 60.0 <= secs - away <= 66.0, f'{start}: giới hạn một trận sau khi chờ', f'{secs:.1f} giây, {bot.result}'


def busy_after_the_player_starts():
    for busy in ('connection', 'covered'):
        def later(game):
            at = game.clock.now - game.bot.started.timestamp()
            if game.screen in ('story_team', 'connection', 'covered', 'battle'):
                game.screen = 'story_team' if at < 20.0 else busy if at < 25.0 else 'battle' if at < 115.0 else 'clear'
        bot, win, _logs, _secs = play('story_team', lambda _g, tap: tap == 'Reconnect', later,
                                      lambda g: setattr(g, 'battle_secs', 1e9))
        yield bot.outcome == 'done' and bot.runs_done == 1, f'người chơi bấm Start rồi {busy} 5 giây: vẫn là một trận', bot.result


def spinner_before_a_repeated_tap():
    places = {'Buy': 'energy_popup', 'Leif': 'energy_popup', 'Cancel': 'energy_popup', 'ready': 'ready', 'clear': 'ready',
              'result': 'ready', 'tap_close': 'tap_close', 'try_again': 'try_again', 'Ready': 'stage'}

    def run(name, spins, answer=None):
        def since(game):
            return game.clock.now - game.times(name)[0] if game.times(name) else -1.0

        def react(game, tap):
            if tap == name and answer is not None and since(game) < answer:
                return True
            return works(game, tap)

        def works(game, tap):
            if tap == 'Leif':
                game.leif_selected = True
            elif tap in ('Buy', 'Cancel', 'Ready'):
                game.go('ready')
            return tap in ('Leif', 'Buy', 'Cancel', 'Ready')

        def later(game):
            game.spins = spins(since(game))
            if answer is not None and since(game) >= answer and not getattr(game, 'answered', False):
                game.answered = True
                if not works(game, name):
                    game.go(AFTER[name])
        return play(places[name], react, later, lambda g: setattr(g, 'leif_selected', name != 'Leif'),
                    buy_energy_with_leif=name != 'Cancel', tap_delay=True)

    for name in places:
        for start in (0.8, *(2.2 + i / 10 for i in range(8))):
            bot, win, _logs, _secs = run(name, lambda at: start <= at < 10.0, 12.2)
            late = [at for at in win.times(name) if start <= at - win.times(name)[0] < 12.2]
            yield (bot.outcome == 'done' and not late and bot.leif_used == (name in ('Buy', 'Leif'))), \
                f'{name}: vòng xoay từ giây {start:.1f} đến 10, kết quả ở giây 12,2 -> không bấm lại', (bot.result, win.taps[:4])
        bot, win, logs, secs = run(name, lambda at: at >= 0.5 and at % 2 < 1, 1e9)
        yield (bot.outcome == 'failed' and len(win.times(name)) == 1 and secs - bot.spinner_secs < arb.UNKNOWN_WAIT + 12
               and bot.leif_used == 0 and unproven(logs) == (name == 'Buy')), \
            f'{name}: vòng xoay chớp tắt mỗi giây -> không bấm lại, dừng', (bot.result, secs, win.taps[:4])


def dark_after_the_spinner():
    """The Ready screen comes back from a fade after the spinner: Start gets its whole wait again."""
    for start in (2.0, 2.5, 2.6, 2.7):
        for dark in (0.3, 0.8, 1.5, 3.5):
            answer = 12.2 + (dark if dark >= arb.GONE_HOLD_STATE['ready'] else 0.0)

            def later(game):
                taps = game.times('ready')
                at = game.clock.now - taps[0] if taps else -1.0
                game.spins = start <= at < 10.0
                if 0 <= at < answer:
                    game.screen = 'unknown' if start <= at < 10.0 + dark else 'ready'
                elif at >= answer and game.screen == 'ready' and not getattr(game, 'answered', False):
                    game.answered = True
                    game.go('battle')
            bot, win, _logs, _secs = play('ready', lambda g, tap: tap == 'ready', later, tap_delay=True)
            late = [at for at in win.times('ready') if start <= at - win.times('ready')[0]]
            yield bot.outcome == 'done' and not late, \
                f'Start: vòng xoay từ giây {start}, tối thêm {dark} giây -> không bấm lại', (bot.result, win.taps[:4])


def button_that_blinks():
    def later(game):
        times = game.times('ready')
        if times:
            game.screen = 'unknown' if 0.3 <= game.clock.now - times[-1] < 0.6 else 'ready'
    bot, win, _logs, _secs = play('ready', ignore('ready', 99), later)
    yield bot.outcome == 'failed' and len(win.times('ready')) == arb.TAPS, 'Start chớp mất rồi hiện lại: vẫn dừng sau 3 lần', bot.result


def next_stages():
    after = {**AFTER, 'stage': 'ready', 'result': 'stage'}

    def story(auto_advance, leaves=False):
        def react(game, tap):
            game.go(after[game.screen])
            if tap == 'result' and auto_advance and game.stage < 1:
                game.stage += 1
            return True

        def later(game):
            if leaves and game.screen == 'stage' and game.stage == 1 and not getattr(game, '_left_once', False):
                game._left_once = True
                game._left_at = game.clock.now
                game.go('covered')
            elif game.screen == 'covered' and game.clock.now - getattr(game, '_left_at', game.battle_since) >= 2.0:
                game.go('stage')
        return play('stage', react, later, runs=2, mode='story')

    bot, win, logs, _secs = story(True)
    said = sum(m.endswith(i18n.t('log_next_stage')) for m in logs)
    yield bot.runs_done == 2 and len(win.times('Ready')) == 2 and said == 1, \
        'bàn kế: game tự chuyển sau trận', f'{said} {bot.result}'
    bot, win, logs, _secs = story(False)
    said = sum(m.endswith(i18n.t('log_next_stage')) for m in logs)
    trace = log_lines(bot)
    yield (bot.runs_done == 2 and len(win.times('Ready')) == 2 and said == 0
           and any('story stage: changed=no' in ln and 'cleared=yes' in ln and 'below=no' in ln and 'chapter_end=yes' in ln for ln in trace)), \
        'hết bàn mới: vẫn đánh đủ số bàn và ghi trace chapter_end=yes', f'{said} {bot.result}'
    bot, win, logs, _secs = story(True, leaves=True)
    said = sum(m.endswith(i18n.t('log_next_stage')) for m in logs)
    yield bot.runs_done == 2 and win.stage == 1 and len(win.times('Ready')) == 2 and said == 1, \
        'màn bàn mới mất rồi hiện lại: vẫn đánh bàn mới', f'{said} {bot.result}'
    real_below = arb.stage_below_score
    arb.stage_below_score = lambda _img, _off=0: 45.0
    try:
        bot, win, logs, _secs = story(False)
    finally:
        arb.stage_below_score = real_below
    trace = log_lines(bot)
    yield (bot.runs_done == 2 and len(win.times('Ready')) == 2
           and any('story stage: changed=no' in ln and 'below=yes' in ln and 'chapter_end=no' in ln for ln in trace)), \
        'bàn đã qua giữa chương: vẫn đánh đủ số bàn và ghi chapter_end=no', bot.result
    delayed_at = {}

    def react_delayed(game, tap):
        game.go(after[game.screen])
        if tap == 'result' and game.stage < 1:
            delayed_at['t'] = game.clock.now
        return True

    def later_delayed(game):
        if 't' in delayed_at and game.stage < 1 and game.clock.now - delayed_at['t'] >= 0.75:
            game.stage += 1
    bot, win, logs, _secs = play('stage', react_delayed, later_delayed, runs=2, mode='story')
    said = sum(m.endswith(i18n.t('log_next_stage')) for m in logs)
    trace = log_lines(bot)
    yield (bot.runs_done == 2 and said == 1
           and any('story stage: changed=yes' in ln and 'chapter_end=no' in ln for ln in trace)), \
        'game tự chuyển bàn trễ 0.75 s: đợi ngắn rồi nhận ra sang bàn mới', f'{said} {bot.result}'
    yield (arb.GONE_HOLD_STATE.get('skip') == 0.3 and arb.GONE_HOLD_STATE.get('story_skip') == 0.3), \
        'skip và story_skip có GONE_HOLD = 0.3 s', arb.GONE_HOLD_STATE


def log_lines(bot):
    with open(bot.logfile, encoding='utf-8') as f:
        lines = f.read().splitlines()
    assert all(LOG_LINE.fullmatch(line) for line in lines), lines
    return [line.split(' ', 1)[1] for line in lines]


def places(lines, *patterns):
    """Line numbers of the matches, all patterns in order; [] when one is missing."""
    found, start = [], 0
    for pattern in patterns:
        at = next((i for i in range(start, len(lines)) if re.match(pattern, lines[i])), None)
        if at is None:
            return []
        found.append(at)
        start = at + 1
    return found


def run_log():
    bot, win, _logs, _secs = play('ready', ignore('ready', 99))
    lines = log_lines(bot)
    tries = [rf'\[TRACE\] {text}' for n in (1, 2, 3) for text in (
        rf'tap Start \(845, 495\) try {n}/3 picture=\d+ ms: sent$', rf'no answer to Start in 2\.[5-9] s, try {n}/3, too few pictures kept to tell if it moves')]
    end = [r'\[TRACE\] \[diag\] stuck frame=960x540', r'\[ERROR\] ', r'\[TRACE\] stop at arb\.py:\d+ act < arb\.py:\d+ _loop < ',
           r'\[TRACE\] last screen ready for \d+\.\d s, ']
    yield (bool(places(lines, r'\[TRACE\] screen ready after', *tries, *end)) and 'try 1/3' not in ''.join(lines[places(lines, *tries)[-1]:])
           and re.fullmatch(r'\[TRACE\] end: result=failed code=err_stuck after=\d+s warnings=0 errors=1 battles=0 leif=0', lines[-1])
           and not any('Start.' in line for line in lines)), 'nhật ký: bấm Start không ăn thì đủ dòng tới lúc dừng', lines[-3:]

    bot, win, _logs, _secs = play('ready')
    lines = log_lines(bot)
    yield (bool(places(lines, r'\[TRACE\] tap Start ', r'\[TRACE\] screen battle \(no known mark\) \d+ ms after Start', r'\[STEP\] Trận 1/1',
                       r'\[TRACE\] screen clear after 3\d\d\d ms', r'\[TRACE\] tap CLEAR ', r'\[TRACE\] screen result \d+ ms after CLEAR',
                       r'\[INFO\] Thắng trận 1/1', r'\[DONE\] ', r'\[TRACE\] end: result=done code=done_runs '))
           and not any('unknown' in line for line in lines)), 'nhật ký: một trận thắng', lines

    def chain(game, tap):
        if tap == 'tap_close' and len(game.times(tap)) < 5:
            game.popup_shift = 60 - game.popup_shift
            return True
    bot, win, _logs, _secs = play('tap_close', chain)
    lines = [line for line in log_lines(bot) if 'Đã đóng một popup' in line]
    yield len(lines) == 5 and all(line.startswith('[STEP]') for line in lines), 'nhật ký: đóng popup là dòng ẩn', lines

    def covers_start(game):
        if game.looks == 3:
            game.go('connection')
    bot, win, _logs, _secs = play('ready', lambda g, tap: tap == 'Reconnect' and (g.go('ready') or True), covers_start)
    lines = log_lines(bot)
    said = sum('đã bấm Start' in line for line in lines)
    yield (bool(places(lines, r'\[TRACE\] tap Start held back: ', r'\[TRACE\] screen connection after', r'\[TRACE\] tap Reconnect ', r'\[TRACE\] tap Start \('))
           and said == 1), 'nhật ký: không bấm được Start thì không báo đã bấm', f'{said} {bot.result}'

    bot, win, _logs, _secs = play('ready', None, lambda g: g.go('connection'), prepare=lambda g: setattr(g, 'message_flees', True))
    held = sum('held back' in line for line in log_lines(bot))
    yield bot.outcome == 'failed' and held <= 3, 'nhật ký: cú bấm bị giữ lại nhiều lần liền nhau chỉ ghi một dòng', held

    def black_for_3_s(game):
        real = game.capture
        game.capture = lambda: None if 2.0 <= game.clock.now - began[0] < 5.0 else real()
        began.append(game.clock.now)
    began = []
    bot, win, _logs, _secs = play('ready', prepare=black_for_3_s)
    lines = [line for line in log_lines(bot) if 'picture:' in line or 'picture back' in line]
    yield (bot.outcome == 'done' and len(lines) == 2 and lines[0] == '[TRACE] no picture: minimized=False content_width=1280'
           and re.fullmatch(r'\[TRACE\] picture back after [23]\.\d s', lines[1])), 'nhật ký: mất hình rồi có lại', lines

    bot, win, _logs, _secs = buying(99, 'covered', 1e9)
    lines = log_lines(bot)
    yield (bool(places(lines, r'\[TRACE\] energy popup: leif_icon=0\.95 .* leif_selected=True', r'\[TRACE\] tap Buy ',
                       r'\[TRACE\] screen covered \d+ ms after Buy', r'\[TRACE\] waited 60\.\d s for the stage after Buy: last screen covered',
                       r'\[TRACE\] Buy not proven: .* leif_number_changed=0 px limit=3', r'\[WARN\] ', r'\[ERROR\] '))
           and ' code=err_after_buy ' in lines[-1]), 'nhật ký: mua không rõ kết quả thì ghi vì sao', lines[-6:]

    bot, win, _logs, _secs = play('energy_popup', lambda g, tap: tap != 'Cancel' or g.go('ready') or True,
                                  prepare=lambda g: setattr(g, 'leif_selected', False), buy_energy_with_leif=True)
    lines = log_lines(bot)
    yield (bool(places(lines, r'\[TRACE\] no answer to Leif option in 2\.[5-9] s, try 3/3', r'\[TRACE\] tap Cancel ',
                       r'\[TRACE\] \[diag\] leif_select before Cancel: .* leif_border=50 ', r'\[ERROR\] '))
           and ' code=err_leif_select ' in lines[-1]), 'nhật ký: không chọn được Leif thì ghi điểm số', lines[-6:]

    bot, win, _logs, _secs = buying(1)
    yield (bool(places(log_lines(bot), r'\[TRACE\] Leif used 0 -> 1 max=1 proof: screen ready', r'\[BUY\] Đã mua 80 Energy')),
           'nhật ký: mua xong là dòng kết quả', bot.result)

    def breaks(_game, _tap):
        raise adb_game.AdbError('input tap')
    bot, win, _logs, _secs = play('ready', breaks)
    lines = log_lines(bot)
    yield (bool(places(lines, r'\[ERROR\] ', r'\[TRACE\] stack AdbError: input tap \| test_waits\.py:\d+ breaks < .* arb\.py:\d+ click < '))
           and 'result=failed code=AdbError' in lines[-1]), 'nhật ký: lỗi bất ngờ có chỗ lỗi', lines[-3:]

    bot, win, _logs, _secs = play('ready', None, lambda g: g.bot.stop())
    lines = log_lines(bot)
    yield 'end: result=stopped code=stopped ' in lines[-1] and lines[-2].startswith('[WARN]'), 'nhật ký: người chơi bấm Dừng', lines[-2:]

    bot, win, _logs, _secs = play('ready', lambda _g, tap: tap == 'battle', auto_always_on=True,
                                  prepare=lambda g: (setattr(g, 'auto_off', True), setattr(g, 'battle_secs', 8.0)))
    lines = [line for line in log_lines(bot) if 'AUTO' in line]
    yield (len(lines) >= 3 and lines[0] == '[TRACE] AUTO off=True: score=0.95 limit=0.88 white=0.90 limit=0.85'
           and re.match(r'\[TRACE\] tap AUTO \(845, 30\) picture=', lines[1])
           and not any('after AUTO' in line for line in lines)), 'nhật ký: điểm số khi quyết định bấm AUTO', lines


def frozen_capture():
    def run_frozen(auto_restore, resume_in_battle=False):
        woke, resets = [], []
        frozen_img, resumed = [None], [False]

        def prepare(g):
            g.CAN_FREEZE_CAPTURE = True
            g.capture_blocked = lambda: 'occluded'
            g.reset_capture = lambda: resets.append(g.clock.now)
            g.wake_no_focus = lambda: woke.append(g.clock.now) or True
            real = g.capture

            def capture():
                if g.taps and not resumed[0]:
                    if frozen_img[0] is None:
                        frozen_img[0] = real()
                    if resume_in_battle and woke:
                        resumed[0] = True
                        g.go('battle')
                        return real()
                    g.clock.now += 0.05
                    return frozen_img[0].copy()
                return real()
            g.capture = capture

        return (*play('ready', ignore('ready', 99) if not resume_in_battle else None, prepare=prepare, auto_restore=auto_restore),
                woke, resets)

    bot, win, _logs, _secs, woke, resets = run_frozen(auto_restore=False)
    yield (bot.outcome == 'failed' and 'code=err_picture_frozen' in log_lines(bot)[-1]
           and len(win.times('ready')) == 1 and resets and not woke), \
        'frozen after Start tap (auto_restore=False): 1 tap, err_picture_frozen', (win.taps, log_lines(bot)[-1])

    bot, win, _logs, _secs, woke, resets = run_frozen(auto_restore=True, resume_in_battle=True)
    yield (bot.outcome == 'done' and len(win.times('ready')) == 1 and bool(woke)), \
        'frozen after Start tap (auto_restore=True): wakes, resumes in battle with 1 tap', (bot.outcome, win.taps, woke)


def main():
    checks = [*repeated_taps(), *late_success(), *popup_chain(), *purchases(), *stop_before_a_tap(), *stop_inside_the_real_click(), *popup_leaves_before_tap(),
              *popup_buttons(),
              *busy_screens(), *connection_in_battle(), *dead_connection(), *battle_clock(), *busy_after_the_player_starts(), *button_that_blinks(), *spinner_before_a_repeated_tap(), *dark_after_the_spinner(), *next_stages(), *run_log(),
              *frozen_capture()]
    return _common.report([(name, passed, detail) for passed, name, detail in checks])


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
