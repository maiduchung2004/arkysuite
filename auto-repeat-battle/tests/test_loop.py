from __future__ import annotations

import os
import re
import sys
import time
from types import SimpleNamespace

import _common  # noqa: E402,F401
import arb  # noqa: E402
import i18n  # noqa: E402
import run_waits  # noqa: E402

i18n.set_language('vi')
from arb import CALIB, RepeatBot, Settings, load_frame  # noqa: E402
from build_assets import GAME_COMMON_CALIB  # noqa: E402

import cv2  # noqa: E402

BS = os.path.join(CALIB, 'epic_seven_1.0.1057')


def frame(name, folder=BS):
    return load_frame(os.path.join(folder, name))


FRAMES = {
    'ready': frame('ready_960x540.png'),
    'battle': frame('battle_auto_on_960x540.png', GAME_COMMON_CALIB),
    'clear': frame('clear_960x540.png'),
    'result': frame('result_960x540.png'),
    'try_again': frame('try_again_960x540.png'),
    'supporter': frame('supporter_960x540.png'),
    'energy_popup': frame('insufficient_energy_960x540.png'),
    'tap_close': frame('tap_close_friendship_960x540.png'),
}
FRAMES['stage'] = frame('stage_ready_960x540.png')
FRAMES['loading'] = None if FRAMES['supporter'] is None else FRAMES['supporter'].copy()
if FRAMES['loading'] is not None:
    x0, y0, x1, y1 = arb.SUPPORTER_READY_HEART_REGION
    FRAMES['loading'][y0:y1, x0:x1] = 0
FRAMES['quick'] = frame('quick_battling_960x540.png')
FRAMES['friend'] = frame('friend_request_960x540.png')
FRAMES['wanted_poster'] = frame('wanted_poster_960x540.png')
FRAMES['spinner'] = frame('connection_loading_960x540.png', GAME_COMMON_CALIB)
FRAMES['connection'] = frame('connection_error_countdown2_960x540.png', GAME_COMMON_CALIB)
FRAMES['story'] = frame('story_dialog_skip_960x540.png', GAME_COMMON_CALIB)
FRAMES['story_skip'] = frame('skip_popup_story_960x540.png', GAME_COMMON_CALIB)
FRAMES['npc'] = frame('friendly_3way_960x540.png')
FRAMES['friendly_dir'] = frame('friendly_4way_talked_960x540.png')
FRAMES['clear_portal'] = frame('friendly_portal_960x540.png')
FRAMES['clear_portal_popup'] = frame('friendly_portal_popup_960x540.png')
FRIENDLY_N = arb.Vision().friendly_dir(FRAMES['friendly_dir'])[1]
TAP_CLOSE_POINT = arb.Vision().tap_close_point(FRAMES['tap_close'])
BUTTONS = {
    'ready': (arb.START_BTN, 'battle'),
    'clear': (arb.CLEAR_TAP, 'result'),
    'result': (arb.RESULT_CONFIRM, 'try_again'),
    'try_again': (arb.TRY_AGAIN, 'supporter'),
    'supporter': (arb.SELECT_TEAM, 'ready'),
    'tap_close': (TAP_CLOSE_POINT, 'result'),
    'stage': (arb.STAGE_READY, 'loading'),
    'quick': (arb.QUICK_TOGGLE, 'ready'),
    'npc': (arb.Vision().npc_bubble(FRAMES['npc']), 'story'),
    'friendly_dir': (FRIENDLY_N, 'clear_portal'),
    'clear_portal': (arb.CLEAR_PORTAL_TAP, 'clear_portal_popup'),
    'clear_portal_popup': (arb.STOP_EXPLORING_BTN, 'clear'),
    'friend': (arb.FRIEND_CANCEL, 'result'),
    'wanted_poster': (arb.WANTED_CONFIRM, 'try_again'),
    'story': (arb.Vision().skip_point(FRAMES['story']), 'story_skip'),
    'story_skip': (arb.SKIP_CONFIRM, 'battle'),
    'connection': (arb.CONNECTION_TAP, None),
}


class FakeWindow:
    """`energy`: battles left before Start / Try again shows the Purchase Energy popup."""

    def __init__(self, start='ready', energy=99, flicker=False, result_dead=0.0, popups=0, animated=False,
                 quick=False, friend=False, wanted=False, conn_taps=0, conn_spin=1.0, minimize=0.0, lose_at=0, story=False):
        self.story = story
        self.lose_at = lose_at
        self.battles = 0
        self.minimize = minimize
        self.min_until = 0.0
        self.restores = 0
        self.restore_fails = False
        self.conn_taps = conn_taps
        self.conn_spin = conn_spin
        self.conn_until = None
        self.friend = friend
        self.wanted = wanted
        self.quick = quick
        self.popups = popups
        self.popups_left = 0
        self.animated = animated
        self.tick = 0
        self.result_dead = result_dead
        self.result_at = None
        self.flicker = flicker
        self.flicker_at = None
        self.state = start
        self.energy = energy
        self.clicks = []
        self.raw_clicks = []
        self.battle_until = None
        self.back_to = None

    def alive(self):
        return True

    def minimized(self):
        return time.time() < self.min_until

    def restore_no_focus(self):
        self.restores += 1
        if not self.restore_fails:
            self.min_until = 0.0

    def cursor_on_game(self):
        return None

    def content_width(self):
        return 1280

    def capture(self):
        if self.flicker_at is not None:
            dt = time.time() - self.flicker_at
            if dt < 0.4:
                return FRAMES['battle'].copy()
            if dt < 1.2:
                return FRAMES['ready'].copy()
            self.flicker_at = None
        if self.state == 'spinner' and time.time() >= self.conn_until:
            self.state = 'connection'
        if self.state == 'loading' and time.time() >= self.loading_until:
            self.state = 'supporter'
        if self.state == 'battle' and self.story and time.time() >= self.battle_until - 0.3:
            self.state, self.story = 'story', False
        if self.state == 'battle' and time.time() >= self.battle_until:
            self.state = 'try_again' if self.battles == self.lose_at else 'clear'
        if self.state == 'result' and self.result_at is None:
            self.result_at = time.time()
        if self.state == 'animated':
            self.tick += 1
            return FRAMES['battle' if self.tick % 2 else 'clear'].copy()[:, ::-1].copy()
        return FRAMES[self.state].copy()

    def click(self, bx, by, hold=0, before_down=None):
        if before_down:
            before_down()
        raw = (bx, by)
        known = ([arb.PE_BUY, arb.PE_CANCEL, arb.PE_LEIF_OPTION] if self.state == 'energy_popup'
                 else [arb.TRY_AGAIN, arb.LEAVE_BTN] if self.state == 'try_again'
                 else [arb.STAGE_READY] if self.state == 'stage'
                 else [BUTTONS[self.state][0]] if self.state in BUTTONS else [])
        tol = {'quick': arb.QUICK_SPREAD, 'story': arb.STORY_SPREAD,
               'npc': arb.NPC_SPREAD, 'friendly_dir': arb.FRIENDLY_DIR_SPREAD, 'clear_portal': arb.FRIENDLY_DIR_SPREAD}.get(
            self.state, arb.TAP_OFFSET)
        near = [p for p in known if abs(bx - p[0]) <= tol[0] and abs(by - p[1]) <= tol[1]]
        assert len(near) == 1, f'{self.state}: cú bấm {raw} không thuộc đúng một nút'
        bx, by = near[0]
        self.raw_clicks.append(raw)
        self.clicks.append((self.state, (round(bx), round(by))))
        if self.state == 'energy_popup':
            if (bx, by) == arb.PE_BUY:
                self.energy += 6
                self.state = self.back_to
            elif (bx, by) == arb.PE_CANCEL:
                self.state = self.back_to
            elif (bx, by) != arb.PE_LEIF_OPTION:
                raise AssertionError(f'click lạ trên popup: {(bx, by)}')
            return
        if self.state == 'try_again' and (bx, by) == arb.LEAVE_BTN:
            self.state = 'stage'
            return
        point, nxt = BUTTONS[self.state]
        assert (bx, by) == point, f'{self.state}: bấm {(bx, by)} thay vì {point}'
        if self.state == 'connection':
            self.conn_taps -= 1
            if self.conn_taps:
                self.state, self.conn_until = 'spinner', time.time() + self.conn_spin
            else:
                self.state = 'try_again'
            return
        if self.state == 'try_again' and self.conn_taps:
            self.state, self.conn_until = 'spinner', time.time() + self.conn_spin
            return
        if self.state == 'result':
            if time.time() - self.result_at < self.result_dead:
                return
            self.result_at = None
        if self.state in ('ready', 'try_again') and self.energy <= 0:
            self.back_to, self.state = self.state, 'energy_popup'
            return
        if self.state == 'supporter' and self.quick:
            self.state, self.quick = 'quick', False
            return
        if self.state == 'stage':
            if getattr(self, 'stage_idx', 0) + 1 < len(getattr(self, 'stage_frames', ())):
                self.stage_idx += 1
                FRAMES['stage'] = self.stage_frames[self.stage_idx]
            if getattr(self, 'view_story', False):
                self.view_story = False
                self.state = 'story'
                return
            self.state, self.loading_until = 'loading', time.time() + 1.0
            return
        if self.state == 'story_skip' and nxt == 'clear':
            self.state, self.battle_until = 'battle', time.time() + 0.5
            return
        if self.state == 'clear' and self.minimize:
            self.min_until, self.minimize = time.time() + self.minimize, 0.0
        if self.state == 'clear' and self.friend:
            self.state = 'friend'
            return
        if self.state == 'result' and self.wanted:
            self.state = 'wanted_poster'
            return
        if self.state == 'clear' and self.popups:
            self.state, self.popups_left = 'tap_close', self.popups
            return
        if self.state == 'tap_close':
            self.popups_left -= 1
            self.state = 'tap_close' if self.popups_left else 'result'
            return
        if self.state == 'result' and self.animated:
            self.state = 'animated'
            return
        if self.state == 'ready':
            self.energy -= 1
            self.battles += 1
            self.battle_until = time.time() + 0.5
            if self.flicker:
                self.flicker_at = time.time()
                self.battle_until += 1.2
        self.state = nxt


def run(win, **cfg):
    logs = []
    bot = RepeatBot(win, Settings(**cfg), on_log=lambda m, _l: logs.append(m))
    bot._run()
    return bot, logs


BATTLE_AUTO_AT = (845, 28)


def ready_starts_with_one_tap(name, ready, auto_always_on):
    saved_ready = FRAMES['ready']
    FRAMES['ready'] = ready
    win, taps = FakeWindow(), []
    real_click = win.click

    def click(bx, by, hold=0, before_down=None):
        if before_down:
            before_down()
        taps.append((win.state, (bx, by)))
        real_click(bx, by, hold=hold)

    win.click = click
    try:
        bot, _ = run(win, runs=1, auto_always_on=auto_always_on)
    finally:
        FRAMES['ready'] = saved_ready
    ready_taps = [at for state, at in taps if state == 'ready']
    good = (bot.outcome == 'done' and bot.runs_done == 1 and len(ready_taps) == 1
            and all(abs(a - b) <= tol for a, b, tol in zip(ready_taps[0], arb.START_BTN, arb.TAP_OFFSET)))
    print('OK  ' if good else 'FAIL', f'{name}, auto_always_on={auto_always_on} -> bấm Start đúng một lần:',
          bot.outcome, ready_taps, bot.result)
    return good


def supporter_switch_off(ready):
    off = ready.copy()
    cv2.rectangle(off, (615, 392), (665, 420), (80, 80, 80), -1)
    return off


def ready_start_cases():
    cases = [('Ready có công tắc Supporter đang tắt', supporter_switch_off(FRAMES['ready']))]
    no_pet = frame('ready_no_pet_960x540.png', os.path.join(CALIB, 'regressions'))
    if no_pet is None:
        print('  (bỏ qua: không có ảnh ready_no_pet)')
    else:
        cases.append(('Ready đội không có pet', no_pet))
    return all([ready_starts_with_one_tap(name, ready, auto_always_on)
                for name, ready in cases for auto_always_on in (False, True)])


def battle_with_auto_taps():
    win = FakeWindow()
    win.on_battle_tap = None
    real_click, real_capture, extended = win.click, win.capture, []

    def click(bx, by, hold=0, before_down=None):
        if before_down:
            before_down()
        if win.state == 'battle' and win.on_battle_tap:
            win.on_battle_tap(bx, by)
        else:
            real_click(bx, by, hold=hold)

    def capture():
        if win.state == 'battle' and not extended:
            extended.append(True)
            win.battle_until = time.time() + 15.0
        return real_capture()

    win.click, win.capture = click, capture
    return win


class SteppedClock:
    def __init__(self):
        self.now = 1000.0

    def time(self):
        return self.now

    def wait(self, secs):
        self.now += secs

    sleep = wait


def auto_tapped_off_after_the_player_turned_it_on(after):
    clock = SteppedClock()
    acts_at, taps = clock.now + after, []

    def cursor():
        reached = clock.now - acts_at + 0.3
        return None if reached < 0 else (500 + int(min(reached, 0.3) * 1000), 30)

    def grab():
        clock.wait(0.05)
        late = clock.now - acts_at
        return late < 0 or late % 0.45 < 0.2

    bot = RepeatBot.__new__(RepeatBot)
    bot._stop, bot._cursor, bot._cursor_moved, bot.adb = clock, None, 0.0, False
    bot.cfg = Settings(tap_delay=False, tap_offset=False)
    bot.check_stop, bot.trace, bot.grab = lambda: None, lambda msg: None, grab
    bot.vision = type('Looks', (), {'battle_auto_off_point': staticmethod(lambda off: BATTLE_AUTO_AT if off else None)})
    bot.win = type('Win', (), {'cursor_on_game': staticmethod(cursor),
                               'click': staticmethod(lambda bx, by, before_down: (before_down(), taps.append(clock.now)))})
    real_time, arb.time, run_waits.time = arb.time, clock, clock
    try:
        arb.random.seed(int(after * 100))
        bot.tap_battle_auto(BATTLE_AUTO_AT)
    finally:
        arb.time = run_waits.time = real_time
    return any(at > acts_at for at in taps)


def auto_stays_off(start, turning, capture=0.05, half_turn=0.45, looks_off=0.2):
    clock = SteppedClock()
    bot = RepeatBot.__new__(RepeatBot)
    bot._stop = clock
    bot.vision = arb.Vision()
    icon_off, icon_on = frame('battle_auto_off_960x540.png', GAME_COMMON_CALIB), FRAMES['battle']

    def grab():
        clock.wait(capture)
        return icon_off if not turning or (clock.now + start * 0.05) % half_turn < looks_off else icon_on

    bot.grab = grab
    real_time, arb.time, run_waits.time = arb.time, clock, clock
    try:
        arb.random.seed(start)
        return bot.battle_auto_stays_off()
    finally:
        arb.time = run_waits.time = real_time


def main():
    ok = True
    still_limit = arb.UNKNOWN_WAIT
    arb.ANSWER_WAIT = 2.0

    win = FakeWindow()
    t0 = time.time()
    bot, logs = run(win, runs=2)
    seq = [s for s, _ in win.clicks]
    want = ['ready', 'clear', 'result', 'try_again', 'supporter', 'ready', 'clear', 'result']
    good = bot.runs_done == 2 and seq == want and bot.result == 'Xong 2 trận.'
    print('OK  ' if good else 'FAIL', '2 trận đủ Energy:', bot.result, seq, f'({time.time() - t0:.1f} s)')
    ok &= good

    win = FakeWindow(energy=1)
    bot, logs = run(win, runs=3)
    good = bot.runs_done == 1 and (('energy_popup', arb.PE_CANCEL) in win.clicks) and \
        all(p != arb.PE_BUY for _, p in win.clicks) and bot.result.startswith('Hết Energy')
    print('OK  ' if good else 'FAIL', 'hết Energy, không mua:', bot.result)
    ok &= good

    win = FakeWindow(energy=1)
    bot, logs = run(win, runs=3, buy_energy_with_leif=True)
    good = bot.runs_done == 3 and bot.leif_used == 1 and bot.result == 'Xong 3 trận.'
    print('OK  ' if good else 'FAIL', 'mua bằng Leif:', bot.result, f'leif={bot.leif_used}')
    ok &= good

    win = FakeWindow(energy=0)
    bot, logs = run(win, runs=20, buy_energy_with_leif=True, max_leif=1)
    good = bot.leif_used == 1 and bot.runs_done == 6 and bot.result.startswith('Hết Energy')
    print('OK  ' if good else 'FAIL', 'giới hạn Leif:', bot.result, f'runs={bot.runs_done}')
    ok &= good

    win = FakeWindow(flicker=True)
    bot, logs = run(win, runs=2)
    starts = sum(1 for st, _ in win.clicks if st == 'ready')
    good = bot.runs_done == 2 and starts == 2
    print('OK  ' if good else 'FAIL', 'Start không bị bấm 2 lần:', bot.result, f'starts={starts}')
    ok &= good

    win = FakeWindow(result_dead=0.7)
    bot, logs = run(win, runs=2)
    confirms = sum(1 for st, _ in win.clicks if st == 'result')
    good = bot.runs_done == 2 and confirms == 2
    print('OK  ' if good else 'FAIL', 'Confirm không bị bấm 2 lần:', bot.result, f'confirms={confirms}')
    ok &= good

    win = FakeWindow(result_dead=2.3)
    bot, logs = run(win, runs=2)
    confirms = sum(1 for st, _ in win.clicks if st == 'result')
    good = bot.runs_done == 2 and confirms == 4 and bot.result == 'Xong 2 trận.'
    print('OK  ' if good else 'FAIL', 'Confirm bị bỏ qua thì bấm lại:', bot.result, f'confirms={confirms}')
    ok &= good

    win = FakeWindow(energy=1)
    t0 = time.time()
    bot, logs = run(win, runs=2, buy_energy_with_leif=True, tap_delay=True, tap_offset=True)
    print(f'     (bật delay: {time.time() - t0:.1f} s cho 2 trận + 1 lần mua Leif)')
    moved = sum(1 for (_, p), r in zip(win.clicks, win.raw_clicks) if (round(r[0]), round(r[1])) != p)
    good = bot.runs_done == 2 and bot.leif_used == 1 and moved >= len(win.clicks) // 2
    print('OK  ' if good else 'FAIL', 'nhịp + vị trí ngẫu nhiên:', bot.result, f'lệch {moved}/{len(win.clicks)} cú bấm')
    ok &= good

    win = FakeWindow(popups=2)
    bot, logs = run(win, runs=2)
    taps = sum(1 for st, _ in win.clicks if st == 'tap_close')
    good = bot.runs_done == 2 and taps == 4 and bot.result == 'Xong 2 trận.'
    print('OK  ' if good else 'FAIL', 'popup Tap to close:', bot.result, f'chạm {taps} lần')
    ok &= good

    arb.UNKNOWN_WAIT = 2.0
    win = FakeWindow(animated=True)
    started = time.time()
    bot, logs = run(win, runs=3)
    good = bot.runs_done == 1 and 'không nhận ra' in bot.result and time.time() - started < 20
    print('OK  ' if good else 'FAIL', 'màn lạ có chuyển động:', bot.result.split(' Ảnh:')[0])
    ok &= good

    saved_ready = FRAMES['ready']
    FRAMES['ready'] = frame('ready_no_supporter_960x540.png')
    win = FakeWindow()
    bot, logs = run(win, runs=2)
    FRAMES['ready'] = saved_ready
    warns = sum('supporter' in m for m in logs)
    good = bot.runs_done == 2 and warns == 0
    print('OK  ' if good else 'FAIL', 'chưa chọn supporter:', bot.result, f'nhắc {warns} lần')
    ok &= good

    win = FakeWindow(start='stage')
    bot, logs = run(win, runs=2)
    seq = [s for s, _ in win.clicks]
    good = bot.runs_done == 2 and seq[:3] == ['stage', 'supporter', 'ready'] and 'loading' not in seq
    print('OK  ' if good else 'FAIL', 'bắt đầu từ màn thông tin bàn:', bot.result, seq[:4])
    ok &= good

    win = FakeWindow(quick=True)
    bot, logs = run(win, runs=3, tap_offset=True)
    seq = [s for s, _ in win.clicks]
    good = bot.runs_done == 3 and seq.count('quick') == 1 and seq[seq.index('quick') + 1] == 'ready'
    print('OK  ' if good else 'FAIL', 'tắt Quick Battling:', bot.result, seq[3:7])
    ok &= good

    win = FakeWindow(friend=True)
    bot, logs = run(win, runs=2, tap_offset=True)
    cancels = [p for st, p in win.clicks if st == 'friend']
    good = bot.runs_done == 2 and len(cancels) == 2 and all(p == arb.FRIEND_CANCEL for p in cancels)
    print('OK  ' if good else 'FAIL', 'popup kết bạn -> Cancel:', bot.result, f'Cancel {len(cancels)} lần')
    ok &= good

    win = FakeWindow(wanted=True)
    bot, logs = run(win, runs=2, tap_offset=True)
    confirms = [p for st, p in win.clicks if st == 'wanted_poster']
    good = bot.runs_done == 2 and len(confirms) >= 1 and all(p == arb.WANTED_CONFIRM for p in confirms)
    print('OK  ' if good else 'FAIL', 'popup Wanted Poster -> Confirm:', bot.result, f'Confirm {len(confirms)} lần')
    ok &= good

    win = FakeWindow()
    bot, logs = run(win, runs=20, max_minutes=0.01)
    seq = [s for s, _ in win.clicks]
    good = 1 <= bot.runs_done < 20 and bot.result.startswith('Hết 0.01 phút') and seq[-1] != 'ready' \
        and seq.count('ready') == bot.runs_done
    print('OK  ' if good else 'FAIL', 'giới hạn thời gian:', bot.result, f'runs={bot.runs_done}')
    ok &= good

    win = FakeWindow(energy=3)
    bot, logs = run(win, runs=0)
    good = bot.runs_done == 3 and bot.result.startswith('Hết Energy') and not bot.done() \
        and bot.total_text() == '∞' and any('3/∞' in m for m in logs) and any('∞ trận' in m for m in logs) \
        and all(p != arb.PE_BUY for _, p in win.clicks)
    print('OK  ' if good else 'FAIL', 'chạy vô hạn:', bot.result, f'runs={bot.runs_done}')
    ok &= good

    win = FakeWindow(conn_taps=2, conn_spin=1.0)
    bot, logs = run(win, runs=2)
    taps = [p for st, p in win.clicks if st == 'connection']
    lost = sum('mất kết nối' in m for m in logs)
    back = sum('kết nối lại: chạy tiếp' in m for m in logs)
    good = bot.runs_done == 2 and bot.result == 'Xong 2 trận.' and len(taps) == 2 and lost == 1 and back == 1
    print('OK  ' if good else 'FAIL', 'mất kết nối -> chạm vào dải, chạy tiếp:', bot.result,
          f'chạm {len(taps)} lần, báo mất {lost}, báo lại {back}')
    ok &= good

    arb.CONNECTION_WAIT = 3.0
    win = FakeWindow(conn_taps=99, conn_spin=0.5)
    bot, logs = run(win, runs=2)
    others = [st for st, _ in win.clicks if st not in ('ready', 'clear', 'result', 'try_again', 'connection')]
    good = bot.outcome == 'failed' and 'không kết nối lại' in bot.result and not others
    print('OK  ' if good else 'FAIL', 'không kết nối lại được -> dừng:', bot.result.split(' Ảnh:')[0])
    ok &= good

    folder = os.path.join(arb.DIAG, f'run_{bot.run_id}')
    jpgs = [f for f in os.listdir(folder) if f.endswith('.jpg')] if os.path.isdir(folder) else []
    said = any(folder in m for m in logs)
    good = 2 <= len(jpgs) <= arb.RECENT_FRAMES and said and jpgs == sorted(jpgs)
    print('OK  ' if good else 'FAIL', 'lỗi -> lưu ảnh trước lỗi:', f'{len(jpgs)} ảnh, nhật ký có thư mục: {said}')
    ok &= good
    win.last_raw = arb.np.zeros((1080, 1920, 3), arb.np.uint8)
    diag_bot = RepeatBot(win, Settings(runs=1), on_log=lambda m, _l: None)
    diag_bot.logfile = os.path.join(arb.LOGS, 'diag.log')
    p = diag_bot.save_debug(arb.np.zeros((arb.BASE_H, arb.BASE_W, 3), arb.np.uint8), 'unknown_screen')
    with open(diag_bot.logfile, encoding='utf-8') as f:
        raw_logs = f.read().splitlines()
    diag_ok = os.path.isfile(p[:-4] + '_raw.png') and len(raw_logs) == 1 and re.search(
        r'\[TRACE\] \[diag\] unknown_screen frame=960x540 raw=1920x1080( \w+=-?\d\.\d\d/b\d\.\d\d){5}', raw_logs[0]) is not None
    print('OK  ' if diag_ok else 'FAIL', 'save_debug ghi [diag] và *_raw.png:', raw_logs[-1:])
    ok &= diag_ok
    win = FakeWindow()
    bot, logs = run(win, runs=1)
    good = bot.outcome == 'done' and not os.path.exists(os.path.join(arb.DIAG, f'run_{bot.run_id}'))
    print('OK  ' if good else 'FAIL', 'chạy xong không lỗi -> không lưu ảnh chẩn đoán')
    ok &= good

    win = FakeWindow()
    logs = []
    bot = RepeatBot(win, Settings(runs=2), on_log=lambda m, _l: logs.append(m))
    bot.start()
    while not win.clicks or win.clicks[-1][0] != 'ready':
        time.sleep(0.02)
    bot.request_pause()
    deadline = time.time() + 10
    while not bot.paused and time.time() < deadline:
        time.sleep(0.05)
    n_clicks = len(win.clicks)
    time.sleep(1.5)
    idle = len(win.clicks) == n_clicks
    at = win.state
    active = bot.elapsed()
    bot.resume()
    bot.thread.join(15)
    good = bot.runs_done == 2 and bot.result == 'Xong 2 trận.' and idle and at == 'try_again' \
        and bot.paused_secs >= 1.4 and active < time.time() - bot.started.timestamp() - 1.4
    print('OK  ' if good else 'FAIL', 'Tạm dừng / Chạy tiếp:', bot.result,
          f'dừng ở {at}, không bấm khi dừng: {idle}, tạm dừng {bot.paused_secs:.1f}s')
    ok &= good

    win = FakeWindow(story=True)
    bot, logs = run(win, runs=2, tap_offset=True)
    seq = [s for s, _ in win.clicks]
    good = bot.result == 'Xong 2 trận.' and seq[:4] == ['ready', 'story', 'story_skip', 'clear'] \
        and seq.count('story') == 1
    print('OK  ' if good else 'FAIL', 'cảnh truyện -> Skip, Confirm:', bot.result, seq[:4])
    ok &= good

    win = FakeWindow(lose_at=2)
    bot, logs = run(win, runs=3)
    seq = [s for s, _ in win.clicks]
    good = bot.outcome == 'failed' and 'có thể đã thua' in bot.result and bot.runs_done == 1 \
        and seq == ['ready', 'clear', 'result', 'try_again', 'supporter', 'ready']
    print('OK  ' if good else 'FAIL', 'thua trận -> dừng, không bấm Try again:', bot.result.split(' Ảnh:')[0],
          f'runs={bot.runs_done}', seq[-2:])
    ok &= good

    saved_limits = arb.STILL_WAIT, arb.UNKNOWN_WAIT
    arb.STILL_WAIT, arb.UNKNOWN_WAIT = 2.0, 2.0
    win = FakeWindow(minimize=3.0)
    bot, logs = run(win, runs=2)
    arb.STILL_WAIT, arb.UNKNOWN_WAIT = saved_limits
    waits = sum('thu nhỏ' in m for m in logs)
    backs = sum('mở lại: chạy tiếp' in m for m in logs)
    wall = time.time() - bot.started.timestamp()
    good = bot.result == 'Xong 2 trận.' and waits == 1 and backs == 1 and bot.paused_secs >= 2.9 \
        and bot.elapsed() < wall - 2.9
    print('OK  ' if good else 'FAIL', 'game bị thu nhỏ -> chờ rồi chạy tiếp:', bot.result,
          f'chờ {bot.paused_secs:.1f}s, báo {waits}/{backs}')
    ok &= good

    win = FakeWindow(minimize=30.0)
    t0 = time.time()
    bot, logs = run(win, runs=2, auto_restore=True)
    auto = sum('đã tự mở lại' in m for m in logs)
    waits = sum('chờ mở lại' in m for m in logs)
    good = (bot.result == 'Xong 2 trận.' and win.restores == 1 and auto == 1 and waits == 0
            and time.time() - t0 < 25 and Settings().auto_restore is False)
    print('OK  ' if good else 'FAIL', 'bật tự mở lại -> tool mở lại game, không chờ:', bot.result,
          f'mở lại {win.restores} lần, báo {auto}, chờ {waits}')
    ok &= good

    win = FakeWindow(minimize=3.0)
    win.restore_fails = True
    bot, logs = run(win, runs=2, auto_restore=True)
    auto = sum('đã tự mở lại' in m for m in logs)
    waits = sum('chờ mở lại' in m for m in logs)
    good = bot.result == 'Xong 2 trận.' and win.restores == 1 and auto == 0 and waits == 1 and bot.paused_secs >= 1.5
    print('OK  ' if good else 'FAIL', 'mở lại không được -> chờ người dùng:', bot.result,
          f'thử mở {win.restores} lần, báo {auto}, chờ {waits}, chờ {bot.paused_secs:.1f}s')
    ok &= good

    arb.UNKNOWN_WAIT, arb.STILL_WAIT = 2.0, 1.0
    win = FakeWindow()
    FRAMES['lost'] = FRAMES['battle']
    old_ready = BUTTONS['ready']
    BUTTONS['ready'] = (arb.START_BTN, 'lost')
    bot, logs = run(win, runs=2)
    BUTTONS['ready'] = old_ready
    good = bot.runs_done == 0 and 'đứng yên' in bot.result and len(win.clicks) == 1
    print('OK  ' if good else 'FAIL', 'màn lạ đứng yên:', bot.result.split(' Ảnh:')[0])
    ok &= good

    orig_stage = FRAMES['stage']
    stage2 = orig_stage.copy()
    cv2.rectangle(stage2, (70, 159), (229, 191), (240, 240, 240), -1)
    try:
        win = FakeWindow(start='stage')
        win.stage_frames, win.stage_idx = [orig_stage, stage2], 0
        bot, logs = run(win, runs=2, mode='story')
        used_leave = ('try_again', arb.LEAVE_BTN) in win.clicks
        no_try_again = ('try_again', arb.TRY_AGAIN) not in win.clicks
        good = bot.result == 'Đã qua 2 bàn.' and used_leave and no_try_again and win.stage_idx == 1
        print('OK  ' if good else 'FAIL', 'Cốt truyện (2 bàn):', bot.result, f'leave={used_leave}')
        ok &= good

        FRAMES['stage'] = orig_stage
        saved_unknown = arb.UNKNOWN_WAIT
        arb.UNKNOWN_WAIT = 10.0
        try:
            win = FakeWindow(start='stage')
            win.stage_frames, win.stage_idx = [orig_stage], 0
            bot, logs = run(win, runs=2, mode='story')
            with open(bot.logfile, encoding='utf-8') as f:
                trace_text = f.read()
            good = (bot.outcome == 'done' and bot.runs_done == 2 and bot.result == 'Đã qua 2 bàn.'
                    and 'story stage: changed=no' in trace_text and 'chapter_end=yes' in trace_text)
            print('OK  ' if good else 'FAIL', 'Cốt truyện (hết chương, vẫn đánh đủ số bàn):', bot.result)
            ok &= good

            FRAMES['stage'] = orig_stage
            win = FakeWindow(start='stage', lose_at=1)
            win.stage_frames, win.stage_idx = [orig_stage], 0
            bot, logs = run(win, runs=2, mode='story')
            defeat_no_retry = not any(st == 'try_again' for st, _ in win.clicks)
            good = (bot.outcome == 'failed' and 'có thể đã thua' in bot.result
                    and bot.runs_done == 0 and defeat_no_retry)
            print('OK  ' if good else 'FAIL', 'Cốt truyện (thua ở bàn đã qua -> dừng lỗi thua):', bot.result.split(' Ảnh:')[0])
            ok &= good
        finally:
            arb.UNKNOWN_WAIT = saved_unknown
    finally:
        FRAMES['stage'] = orig_stage

    win = FakeWindow()
    win.via_adb = True
    prepared = []
    win.prepare = lambda: prepared.append(1) or {'capture': 'MuMu', 'capture_ms': 12, 'touch': 'MaaTouch'}
    win.cursor_on_game = lambda: (500, 300)
    bot, logs = run(win, runs=1)
    good = bot.result == 'Xong 1 trận.' and prepared == [1] and any('MaaTouch' in m for m in logs)
    print('OK  ' if good else 'FAIL', 'giả lập (via_adb):', bot.result, f'prepare={prepared}')
    ok &= good

    orig_stage = FRAMES['stage']
    view_stage = frame('stage_view_story_960x540.png')
    old_skip = BUTTONS['story_skip']
    try:
        FRAMES['stage'] = view_stage
        BUTTONS['story_skip'] = (arb.SKIP_CONFIRM, 'stage')
        win = FakeWindow(start='stage')
        win.view_story = True
        win.stage_frames, win.stage_idx = [view_stage, orig_stage], 0
        bot, logs = run(win, runs=1, mode='story')
        seq = [st for st, _ in win.clicks]
        good = bot.result == 'Đã qua 1 bàn.' and seq[:4] == ['stage', 'story', 'story_skip', 'stage']
        print('OK  ' if good else 'FAIL', 'View Story -> sang bàn kế:', bot.result, seq)
        ok &= good
    finally:
        FRAMES['stage'] = orig_stage
        BUTTONS['story_skip'] = old_skip

    old_ready = BUTTONS['ready']
    try:
        BUTTONS['ready'], BUTTONS['story_skip'] = (arb.START_BTN, 'npc'), (arb.SKIP_CONFIRM, 'friendly_dir')
        win = FakeWindow(start='ready')
        bot, logs = run(win, runs=1)
        seq = [st for st, _ in win.clicks]
        good = (bot.result == 'Xong 1 trận.'
                and seq == ['ready', 'npc', 'story', 'story_skip', 'friendly_dir', 'clear_portal', 'clear_portal_popup', 'clear', 'result'])
        print('OK  ' if good else 'FAIL', 'Friendly Stage (nói chuyện NPC -> hướng đỏ -> Clear Portal):', bot.result, seq)
        ok &= good
    finally:
        BUTTONS['ready'], BUTTONS['story_skip'] = old_ready, old_skip

    saved_ready = FRAMES['ready']
    try:
        FRAMES['ready'] = frame('ready_hunt_960x540.png')
        win = FakeWindow()
        bot, logs = run(win, runs=2)
        warns = sum('supporter' in m for m in logs)
        good = bot.runs_done == 2 and warns == 0
        print('OK  ' if good else 'FAIL', 'Hunt không có supporter:', bot.result, f'nhắc {warns} lần')
        ok &= good
    finally:
        FRAMES['ready'] = saved_ready

    FRAMES['inv_full'] = frame('inv_full_hero_960x540.png')
    old_ready = BUTTONS['ready']
    try:
        BUTTONS['ready'] = (arb.START_BTN, 'inv_full')
        win = FakeWindow()
        bot, logs = run(win, runs=2)
        good = bot.outcome == 'failed' and 'Túi đồ đã đầy' in bot.result and len(win.clicks) == 1
        print('OK  ' if good else 'FAIL', 'chật kho:', bot.result.split(' Ảnh:')[0])
        ok &= good
    finally:
        BUTTONS['ready'] = old_ready
        FRAMES.pop('inv_full', None)

    FRAMES['ok_popup'] = frame('connection_unlocked_960x540.png')
    BUTTONS['ok_popup'] = (arb.OK_POPUP_BTN, 'try_again')
    old_result = BUTTONS['result']
    try:
        BUTTONS['result'] = (arb.RESULT_CONFIRM, 'ok_popup')
        win = FakeWindow()
        bot, logs = run(win, runs=2)
        seq = [st for st, _ in win.clicks]
        good = bot.runs_done == 2 and 'ok_popup' in seq and any('Thông báo: đã bấm OK.' in m for m in logs)
        print('OK  ' if good else 'FAIL', 'Popup chỉ có nút OK:', bot.result, seq)
        ok &= good
    finally:
        BUTTONS['result'] = old_result
        BUTTONS.pop('ok_popup', None)
        FRAMES.pop('ok_popup', None)

    FRAMES['rank_up'] = frame('rank_up_960x540.png')
    BUTTONS['rank_up'] = (arb.RANK_UP_TAP, 'clear')
    old_ready = BUTTONS['ready']
    try:
        BUTTONS['ready'] = (arb.START_BTN, 'rank_up')
        win = FakeWindow()
        bot, logs = run(win, runs=2)
        seq = [st for st, _ in win.clicks]
        good = (bot.runs_done == 2 and 'rank_up' in seq and 'clear' in seq
                and any('Lên cấp tài khoản: đã đóng.' in m for m in logs))
        print('OK  ' if good else 'FAIL', 'Rank Up trước CLEAR (bấm mũi tên v, chạy tiếp):', bot.result, seq)
        ok &= good

        win = FakeWindow(start='rank_up')
        bot, logs = run(win, runs=1)
        good = bot.outcome == 'failed' and 'Không thấy màn của bàn cần đánh' in bot.result
        print('OK  ' if good else 'FAIL', 'Rank Up không phải màn bắt đầu:', bot.result)
        ok &= good
    finally:
        BUTTONS['ready'] = old_ready
        BUTTONS.pop('rank_up', None)
        FRAMES.pop('rank_up', None)

    skip_tut_im = frame('skip_tutorial_battle_auto_speed_960x540.png', GAME_COMMON_CALIB)
    quick_menu_im = frame('quick_menu_960x540.png')
    FRAMES['skip_tutorial'] = skip_tut_im
    FRAMES['quick_menu'] = quick_menu_im
    BUTTONS['skip_tutorial'] = (arb.Vision().skip_tutorial_point(skip_tut_im), 'quick_menu')
    BUTTONS['quick_menu'] = (arb.Vision().quick_menu_close_point(quick_menu_im), 'stage')
    old_stage = BUTTONS['stage']
    old_result = BUTTONS['result']
    try:
        BUTTONS['result'] = (arb.RESULT_CONFIRM, 'skip_tutorial')
        win = FakeWindow(start='stage')
        bot, logs = run(win, runs=1, mode='story')
        seq = [st for st, _ in win.clicks]
        good = (bot.runs_done == 1 and 'skip_tutorial' in seq and 'quick_menu' in seq
                and any('Hướng dẫn: đã bấm Skip Tutorial.' in m for m in logs)
                and any('Menu nhanh: đã đóng.' in m for m in logs))
        print('OK  ' if good else 'FAIL', 'Skip Tutorial -> Quick Menu -> Stage:', bot.result, seq)
        ok &= good

        BUTTONS['skip_tutorial'] = (arb.Vision().skip_tutorial_point(skip_tut_im), 'story_skip')
        old_ss = BUTTONS['story_skip']
        BUTTONS['story_skip'] = (arb.SKIP_CONFIRM, 'quick_menu')
        win = FakeWindow(start='stage')
        bot, logs = run(win, runs=1, mode='story')
        seq = [st for st, _ in win.clicks]
        BUTTONS['story_skip'] = old_ss
        good = (bot.runs_done == 1 and 'skip_tutorial' in seq and 'story_skip' in seq and 'quick_menu' in seq)
        print('OK  ' if good else 'FAIL', 'Skip Tutorial -> Story Skip -> Quick Menu -> Stage:', bot.result, seq)
        ok &= good

        for bad_start, label in (('skip_tutorial', 'Skip Tutorial'), ('quick_menu', 'Quick Menu')):
            win = FakeWindow(start=bad_start)
            bot, logs = run(win, runs=1)
            good = bot.outcome == 'failed' and 'Không thấy màn của bàn cần đánh' in bot.result
            print('OK  ' if good else 'FAIL', f'{label} không phải màn bắt đầu:', bot.result)
            ok &= good

        BUTTONS['skip_tutorial'] = (arb.Vision().skip_tutorial_point(skip_tut_im), 'skip_tutorial')
        BUTTONS['result'] = (arb.RESULT_CONFIRM, 'skip_tutorial')
        win = FakeWindow(start='stage')
        bot, logs = run(win, runs=1, mode='story')
        good = (bot.outcome == 'failed'
                and sum(1 for st, _ in win.clicks if st == 'skip_tutorial') == arb.TAPS)
        print('OK  ' if good else 'FAIL', 'Skip Tutorial kẹt dừng sau TAPS lần:', bot.result)
        ok &= good

        BUTTONS['skip_tutorial'] = (arb.Vision().skip_tutorial_point(skip_tut_im), 'quick_menu')
        BUTTONS['quick_menu'] = (arb.Vision().quick_menu_close_point(quick_menu_im), 'quick_menu')
        win = FakeWindow(start='stage')
        bot, logs = run(win, runs=1, mode='story')
        good = (bot.outcome == 'failed'
                and sum(1 for st, _ in win.clicks if st == 'quick_menu') == arb.TAPS)
        print('OK  ' if good else 'FAIL', 'Quick Menu kẹt dừng sau TAPS lần:', bot.result)
        ok &= good
    finally:
        BUTTONS['stage'] = old_stage
        BUTTONS['result'] = old_result
        BUTTONS.pop('skip_tutorial', None)
        BUTTONS.pop('quick_menu', None)
        FRAMES.pop('skip_tutorial', None)
        FRAMES.pop('quick_menu', None)

    FRAMES['story_team'] = frame('ready_story_team_960x540.png')
    try:
        win = FakeWindow(start='story_team')
        bot = arb.RepeatBot(win, arb.Settings(runs=1, mode='repeat', language='vi'))
        seen_wait = []
        orig_update = bot.on_update
        def track_update(b):
            if b.waiting and b.waiting_reason == 'story_team':
                seen_wait.append(True)
                win.state = 'battle'
                win.battle_until = time.time() + 0.2
            orig_update(b)
        bot.on_update = track_update
        logs = []
        bot.on_log = lambda m, _l: logs.append(m)
        bot.start()
        bot.thread.join(timeout=15)
        good = bot.runs_done == 1 and bool(seen_wait) and any('Story Team' in m for m in logs)
        print('OK  ' if good else 'FAIL', 'Story Team (chờ -> chạy tiếp):', bot.result, f'waited={bool(seen_wait)}')
        ok &= good
    finally:
        FRAMES.pop('story_team', None)

    st_full = frame('ready_story_team_960x540.png').copy()
    cv2.rectangle(st_full, (130, 180), (500, 410), (40, 40, 40), -1)
    FRAMES['story_team'] = st_full
    BUTTONS['story_team'] = (arb.START_BTN, 'clear')
    try:
        win = FakeWindow(start='story_team')
        bot, logs = run(win, runs=1)
        seq = [st for st, _ in win.clicks]
        good = bot.runs_done == 1 and not bot.waiting and seq[:2] == ['story_team', 'clear']
        print('OK  ' if good else 'FAIL', 'Story Team đủ đội -> bấm Start:', bot.result, seq)
        ok &= good
    finally:
        BUTTONS.pop('story_team', None)
        FRAMES.pop('story_team', None)

    saved_ready = FRAMES['ready']
    saved_battle = FRAMES['battle']
    saved_every, saved_again = arb.BATTLE_AUTO_EVERY, arb.BATTLE_AUTO_AGAIN
    try:
        FRAMES['ready'] = supporter_switch_off(saved_ready)
        FRAMES['battle'] = frame('battle_auto_off_960x540.png', GAME_COMMON_CALIB)
        arb.BATTLE_AUTO_EVERY = arb.BATTLE_AUTO_AGAIN = 0.05
        win = FakeWindow()
        orig_click = win.click
        def click_auto(bx, by, hold=0.12, before_down=None):
            if before_down:
                before_down()
            if win.state == 'battle' and abs(bx - 845) <= 15 and abs(by - 28) <= 15:
                FRAMES['battle'] = saved_battle
                return
            return orig_click(bx, by, hold=hold)
        win.click = click_auto
        bot = arb.RepeatBot(win, arb.Settings(runs=1, mode='repeat', auto_always_on=True, language='vi'))
        logs = []
        bot.on_log = lambda m, _l: logs.append(m)
        win.battle_until = time.time() + 0.5
        orig_cap = win.capture
        def cap_hold():
            if win.state == 'battle' and FRAMES['battle'] is not saved_battle:
                win.battle_until = time.time() + 0.3
            return orig_cap()
        win.capture = cap_hold
        bot.start()
        bot.thread.join(timeout=15)
        good = (bot.runs_done == 1
                and [state for state, _ in win.clicks].count('ready') == 1
                and any('trong trận đang tắt: đã bật lên' in m for m in logs))
        print('OK  ' if good else 'FAIL', 'Luôn bật AUTO chỉ bấm nút AUTO trong trận:', bot.result)
        ok &= good
    finally:
        FRAMES['ready'] = saved_ready
        FRAMES['battle'] = saved_battle
        arb.BATTLE_AUTO_EVERY, arb.BATTLE_AUTO_AGAIN = saved_every, saved_again

    real_off_point, saved_static = arb.Vision.battle_auto_off_point, arb.UNKNOWN_WAIT
    try:
        arb.BATTLE_AUTO_EVERY, arb.UNKNOWN_WAIT = 0.0, 30.0
        win, looks, auto_taps = battle_with_auto_taps(), [0], []
        win.on_battle_tap = lambda bx, by: auto_taps.append((bx, by))
        def turning_icon(self, im):
            looks[0] += 1
            if looks[0] >= 14:
                win.battle_until = time.time()
            return None if looks[0] % 7 == 0 else BATTLE_AUTO_AT
        arb.Vision.battle_auto_off_point = turning_icon
        bot, logs = run(win, runs=1, auto_always_on=True)
        good = bot.runs_done == 1 and looks[0] >= 14 and not auto_taps
        print('OK  ' if good else 'FAIL', 'AUTO đang bật (biểu tượng xoay) không bị bấm tắt:', bot.result,
              f'taps={len(auto_taps)} looks={looks[0]}')
        ok &= good

        win, looks = battle_with_auto_taps(), [0]
        def minimized_during_extra_looks(self, im):
            looks[0] += 1
            if looks[0] == 4:
                win.min_until = time.time() + 3.2
                win.battle_until = win.min_until + 1.5
            return BATTLE_AUTO_AT if looks[0] <= 4 else None
        arb.Vision.battle_auto_off_point = minimized_during_extra_looks
        bot, logs = run(win, runs=1, auto_always_on=True, battle_timeout_min=0.05)
        good = bot.runs_done == 1 and looks[0] > 4 and bot.paused_secs > 3
        print('OK  ' if good else 'FAIL', 'game bị thu nhỏ lúc đang nhìn AUTO -> không tính vào giới hạn một trận:',
              bot.result, f'looks={looks[0]}')
        ok &= good
    finally:
        arb.Vision.battle_auto_off_point = real_off_point
        arb.BATTLE_AUTO_EVERY, arb.UNKNOWN_WAIT = saved_every, saved_static

    try:
        arb.BATTLE_AUTO_EVERY, arb.BATTLE_AUTO_AGAIN, arb.UNKNOWN_WAIT = 1.5, 0.3, 30.0
        win, looked_at = battle_with_auto_taps(), []
        def off_in_the_second_look(self, im):
            looked_at.append(time.time())
            if len(looked_at) == 4:
                win.battle_until = time.time()
            return BATTLE_AUTO_AT if len(looked_at) == 2 else None
        arb.Vision.battle_auto_off_point = off_in_the_second_look
        bot, logs = run(win, runs=1, auto_always_on=True)
        gaps = [b - a for a, b in zip(looked_at, looked_at[1:])][:3]
        good = (bot.runs_done == 1 and len(gaps) == 3 and gaps[0] >= 1.5 and 0.3 <= gaps[1] < 1.4 and gaps[2] >= 1.5
                and saved_every + saved_again < still_limit / 2)
        print('OK  ' if good else 'FAIL', 'AUTO đang bật thì nhìn thưa, thấy tắt một lần thì nhìn lại ngay:',
              ' '.join(f'{gap:.2f}' for gap in gaps))
        ok &= good
    finally:
        arb.Vision.battle_auto_off_point = real_off_point
        arb.BATTLE_AUTO_EVERY, arb.BATTLE_AUTO_AGAIN, arb.UNKNOWN_WAIT = saved_every, saved_again, saved_static

    slow = sum(auto_stays_off(start, turning=True, capture=0.6, half_turn=0.69, looks_off=0.12) for start in range(1000))
    good = slow < 10
    print('OK  ' if good else 'FAIL', f'chụp chậm 0,6 giây một ảnh, AUTO đang quay: {slow}/1000 lần tưởng là tắt')
    ok &= good

    turning = [auto_stays_off(start, turning=True) for start in range(10)]
    still = auto_stays_off(0, turning=False)
    good = not any(turning) and still
    print('OK  ' if good else 'FAIL', f'nhìn thêm trước khi bấm AUTO: xoay -> {sum(turning)}/10 lần bấm, đứng yên -> {still}')
    ok &= good

    wrong = sum(auto_tapped_off_after_the_player_turned_it_on(step * 0.02) for step in range(100))
    print('FAIL' if wrong else 'OK  ', f'người chơi tự bật AUTO lúc tool đang nhìn: {wrong}/100 lần bị bấm tắt')
    ok &= not wrong

    ok &= ready_start_cases()

    orig_stage = FRAMES['stage']
    stage2 = orig_stage.copy()
    cv2.rectangle(stage2, (70, 159), (229, 191), (240, 240, 240), -1)
    try:
        win = FakeWindow(start='stage', result_dead=1.2)
        win.stage_frames, win.stage_idx = [orig_stage, stage2], 0
        bot, logs = run(win, runs=2, mode='story')
        confirms = sum(1 for st, _ in win.clicks if st == 'result')
        good = bot.result == 'Đã qua 2 bàn.' and confirms == 2
        print('OK  ' if good else 'FAIL', 'Cốt truyện: Confirm MVP về màn chọn bàn bấm một lần:', bot.result,
              f'confirms={confirms}')
        ok &= good
    finally:
        FRAMES['stage'] = orig_stage

    win = FakeWindow(result_dead=1.2)
    bot, logs = run(win, runs=3)
    confirms = sum(1 for st, _ in win.clicks if st == 'result')
    good = bot.runs_done == 3 and confirms == 3 and bot.result == 'Xong 3 trận.'
    print('OK  ' if good else 'FAIL', 'Lặp bàn: mỗi trận bấm Confirm một lần ở màn MVP:', bot.result, f'confirms={confirms}')
    ok &= good

    class Clock:
        def __init__(self):
            self.now, self.naps = 1000.0, []

        def time(self):
            return self.now

        def sleep(self, s):
            self.naps.append(round(s, 3))
            self.now += s

    real_time = arb.time

    def poll(adb, capture_ms, timeout=1.0):
        clock = Clock()
        bot = RepeatBot.__new__(RepeatBot)
        bot.adb, bot.paused_secs = adb, 0.0
        bot._stop = SimpleNamespace(wait=clock.sleep, is_set=lambda: False)

        class Win:
            last_capture_ms = capture_ms
        bot.win = Win()

        def grab(timeout=15.0):
            clock.now += capture_ms / 1000.0
            return None
        bot.grab = grab
        arb.time = run_waits.time = clock
        try:
            got = bot.wait_for(lambda im: False, timeout)
        finally:
            arb.time = run_waits.time = real_time
        return got, clock.naps, clock.now - 1000.0
    _, naps_fast, spent_fast = poll(True, 40.0)
    _, naps_slow, spent_slow = poll(True, 300.0)
    _, naps_steam, spent_steam = poll(False, 40.0)
    good = (naps_fast and set(naps_fast) == {0.06} and naps_slow == [] and naps_steam and set(naps_steam) == {0.1}
            and 1.0 <= spent_fast < 1.1 and 1.0 <= spent_slow < 1.3 and 1.0 <= spent_steam < 1.15)
    print('OK  ' if good else 'FAIL', 'wait_for ADB trừ thời gian chụp:', naps_fast[:3], naps_slow, naps_steam[:3],
          f'{spent_fast:.2f}/{spent_slow:.2f}/{spent_steam:.2f}s')
    ok &= good
    return ok


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
