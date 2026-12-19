"""Chạy vòng lặp của RepeatBot trên cửa sổ game giả (phát lại ảnh ghi 25/11), không đụng tới game thật.

python tests/test_loop.py
"""
from __future__ import annotations

import os
import sys
import time

import _common  # noqa: E402,F401  (trước arb: log / ảnh lỗi / lịch sử ghi vào thư mục tạm, tự xoá khi thoát)
import arb  # noqa: E402
import i18n  # noqa: E402

i18n.set_language('vi')       # các kiểm tra bên dưới so chữ tiếng Việt
from arb import CALIB, RepeatBot, Settings, load_frame  # noqa: E402
from build_assets import GAME_COMMON_CALIB  # noqa: E402

import cv2  # noqa: E402

BS = os.path.join(CALIB, 'epic_seven_1.0.1053')


def frame(name, folder=BS):
    return load_frame(os.path.join(folder, name))


FRAMES = {
    'ready': frame('ready_story_background_battling_cleared_960x540.png'),
    'battle': frame('battle_auto_on_960x540.png', GAME_COMMON_CALIB),
    'clear': frame('clear_story_missions_done_960x540.png'),
    'result': frame('result_story_960x540.png'),
    'try_again': frame('try_again_960x540.png'),
    'supporter': frame('select_supporter_story_background_battling_cleared_960x540.png'),
    'energy_popup': frame('insufficient_energy_960x540.png'),
    'tap_close': frame('friendship_level_up_960x540.png'),
}
FRAMES['stage'] = frame('stage_info_story_background_battling_cleared_960x540.png')
# Preserve the title and Select Team button while simulating an empty supporter list.
FRAMES['loading'] = None if FRAMES['supporter'] is None else FRAMES['supporter'].copy()
if FRAMES['loading'] is not None:
    x0, y0, x1, y1 = arb.SUPPORTER_READY_HEART_REGION
    FRAMES['loading'][y0:y1, x0:x1] = 0
FRAMES['quick'] = frame('quick_battling_960x540.png')
FRAMES['friend'] = frame('friend_request_960x540.png')
# game mất kết nối (ảnh Secret Shop 15/11): vòng xoay chờ server, rồi dải "There was a connection error..."
FRAMES['spinner'] = frame('connection_loading_960x540.png', GAME_COMMON_CALIB)
FRAMES['connection'] = frame('connection_error_countdown2_960x540.png', GAME_COMMON_CALIB)
# cảnh truyện giữa lúc auto + popup xác nhận bỏ qua
FRAMES['story'] = frame('story_dialog_skip_960x540.png', GAME_COMMON_CALIB)
FRAMES['story_skip'] = frame('skip_popup_story_960x540.png', GAME_COMMON_CALIB)
# Friendly Stage: 3 ngã (ưu tiên hướng đỏ N), cổng Clear Portal và popup Stop Exploring
FRAMES['friendly_dir'] = frame('friendly_stage_junction_3way_960x540.png')
FRAMES['clear_portal'] = frame('friendly_stage_clear_portal_960x540.png')
FRAMES['clear_portal_popup'] = frame('friendly_stage_stop_exploring_popup_960x540.png')
FRIENDLY_N = arb.Vision().friendly_dir(FRAMES['friendly_dir'])[1]
TAP_CLOSE_POINT = arb.Vision().tap_close_point(FRAMES['tap_close'])
BUTTONS = {             # màn hiện tại -> (nút đúng, màn kế tiếp)
    'ready': (arb.START_BTN, 'battle'),
    'clear': (arb.CLEAR_TAP, 'result'),
    'result': (arb.RESULT_CONFIRM, 'try_again'),
    'try_again': (arb.TRY_AGAIN, 'supporter'),
    'supporter': (arb.SELECT_TEAM, 'ready'),
    'tap_close': (TAP_CLOSE_POINT, 'result'),
    'stage': (arb.STAGE_READY, 'loading'),
    'quick': (arb.QUICK_TOGGLE, 'ready'),
    'friendly_dir': (FRIENDLY_N, 'clear_portal'),
    'clear_portal': (arb.CLEAR_PORTAL_TAP, 'clear_portal_popup'),
    'clear_portal_popup': (arb.STOP_EXPLORING_BTN, 'clear'),
    'friend': (arb.FRIEND_CANCEL, 'result'),
    'story': (arb.Vision().skip_point(FRAMES['story']), 'story_skip'),       # nút Skip tìm thấy ở góc trên phải
    'story_skip': (arb.SKIP_CONFIRM, 'battle'),
    'connection': (arb.CONNECTION_TAP, None),        # chạm vào dải -> game kết nối lại (màn kế tiếp tuỳ bài thử)
}


class FakeWindow:
    """energy: số trận còn đủ Energy (hết thì bấm Start / Try again hiện popup Purchase Energy)."""

    def __init__(self, start='ready', energy=99, flicker=False, result_dead=0.0, popups=0, animated=False,
                 quick=False, friend=False, conn_taps=0, conn_spin=1.0, minimize=0.0, lose_at=0, story=False):
        self.story = story              # giữa trận đầu: cảnh truyện (Skip -> Confirm) rồi đánh tiếp
        self.lose_at = lose_at          # trận thứ ngần ấy thua: hết trận về thẳng màn Try again (không CLEAR / MVP)
        self.battles = 0
        self.minimize = minimize        # bấm CLEAR trận đầu -> cửa sổ game bị thu nhỏ ngần ấy giây
        self.min_until = 0.0
        self.restores = 0             # số lần tool tự mở lại cửa sổ (công tắc auto_restore)
        self.restore_fails = False    # cửa sổ không chịu mở lại (tool phải chờ người dùng)
        self.conn_taps = conn_taps      # bấm Try again lần đầu -> mất kết nối: phải chạm vào dải ngần ấy lần
        self.conn_spin = conn_spin      # vòng xoay chờ server trước mỗi lần game báo mất kết nối (giây)
        self.conn_until = None
        self.friend = friend            # sau màn CLEAR: popup mời kết bạn với supporter (mỗi trận)
        self.quick = quick              # Select Team -> màn xếp đội ở chế độ Quick Battling (một lần)
        self.popups = popups            # số popup "Tap to close." nối tiếp hiện sau màn CLEAR (đè lên màn MVP)
        self.popups_left = 0
        self.animated = animated        # Confirm ở màn MVP -> màn lạ có chuyển động (không bao giờ đứng yên)
        self.tick = 0
        self.result_dead = result_dead  # màn MVP bỏ qua cú bấm trong ngần ấy giây đầu (như game thật 25/11)
        self.result_at = None
        self.flicker = flicker      # sau khi bấm Start: nút bị hiệu ứng chạm che 0.4 s, rồi màn Ready hiện lại 0.8 s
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
                return FRAMES['battle'].copy()          # nhận là None (màn khác)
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
            return FRAMES['battle' if self.tick % 2 else 'clear'].copy()[:, ::-1].copy()   # lật ngang: không khớp màn nào
        return FRAMES[self.state].copy()

    def click(self, bx, by, hold=0):
        raw = (bx, by)
        # "Vị trí click ngẫu nhiên": cú bấm phải nằm trong ±TAP_OFFSET quanh đúng một nút của màn đang hiện; quy về
        # tâm nút đó (nút ở các màn khác nhau có thể gần nhau: Start / Confirm / Try again đều ở góc dưới phải)
        known = ([arb.PE_BUY, arb.PE_CANCEL, arb.PE_LEIF_OPTION] if self.state == 'energy_popup'
                 else [arb.TRY_AGAIN, arb.LEAVE_BTN] if self.state == 'try_again'
                 else [arb.STAGE_READY, arb.NEXT_STAGE_BTN] if self.state == 'stage'
                 else [BUTTONS[self.state][0]] if self.state in BUTTONS else [])
        tol = {'quick': arb.QUICK_SPREAD, 'story': arb.STORY_SPREAD,
               'friendly_dir': arb.FRIENDLY_DIR_SPREAD, 'clear_portal': arb.FRIENDLY_DIR_SPREAD}.get(
            self.state, arb.TAP_OFFSET)  # nút nhỏ: lệch ít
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
        if self.state == 'stage' and (bx, by) == arb.NEXT_STAGE_BTN:
            if getattr(self, 'stage_idx', 0) + 1 < len(getattr(self, 'stage_frames', ())):
                self.stage_idx += 1
                FRAMES['stage'] = self.stage_frames[self.stage_idx]
            return
        point, nxt = BUTTONS[self.state]
        assert (bx, by) == point, f'{self.state}: bấm {(bx, by)} thay vì {point}'
        if self.state == 'connection':
            self.conn_taps -= 1
            if self.conn_taps:                      # vẫn chưa có mạng: lại vòng xoay rồi lại báo lỗi
                self.state, self.conn_until = 'spinner', time.time() + self.conn_spin
            else:                                   # kết nối lại: game về màn trước đó, thao tác chưa được thực hiện
                self.state = 'try_again'
            return
        if self.state == 'try_again' and self.conn_taps:
            self.state, self.conn_until = 'spinner', time.time() + self.conn_spin
            return
        if self.state == 'result':
            if time.time() - self.result_at < self.result_dead:
                return                              # cú bấm quá sớm: game bỏ qua
            self.result_at = None
        if self.state in ('ready', 'try_again') and self.energy <= 0:
            self.back_to, self.state = self.state, 'energy_popup'
            return
        if self.state == 'supporter' and self.quick:
            self.state, self.quick = 'quick', False
            return
        if self.state == 'stage':
            if getattr(self, 'view_story', False):
                self.view_story = False
                self.state = 'story'
                return
            self.state, self.loading_until = 'loading', time.time() + 1.0     # tải danh sách supporter 1 giây
            return
        if self.state == 'story_skip' and nxt == 'clear':
            self.state, self.battle_until = 'battle', time.time() + 0.5
            return
        if self.state == 'clear' and self.minimize:
            self.min_until, self.minimize = time.time() + self.minimize, 0.0
        if self.state == 'clear' and self.friend:
            self.state = 'friend'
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


def main():
    ok = True

    # 1) 2 trận, đủ Energy: Start -> CLEAR -> Confirm -> Try again -> Select Team -> Start -> ... -> dừng ở Try again
    win = FakeWindow()
    t0 = time.time()
    bot, logs = run(win, runs=2)
    seq = [s for s, _ in win.clicks]
    want = ['ready', 'clear', 'result', 'try_again', 'supporter', 'ready', 'clear', 'result']
    good = bot.runs_done == 2 and seq == want and bot.result == 'Xong 2 trận.'
    print('OK  ' if good else 'FAIL', '2 trận đủ Energy:', bot.result, seq, f'({time.time() - t0:.1f} s)')
    ok &= good

    # 2) hết Energy, chưa bật mua Leif -> Cancel và dừng, không bấm Buy
    win = FakeWindow(energy=1)
    bot, logs = run(win, runs=3)
    good = bot.runs_done == 1 and (('energy_popup', arb.PE_CANCEL) in win.clicks) and \
        all(p != arb.PE_BUY for _, p in win.clicks) and bot.result.startswith('Hết Energy')
    print('OK  ' if good else 'FAIL', 'hết Energy, không mua:', bot.result)
    ok &= good

    # 3) hết Energy, bật mua bằng Leif -> Buy (ô Leif đang chọn) rồi đánh tiếp đủ 3 trận
    win = FakeWindow(energy=1)
    bot, logs = run(win, runs=3, buy_energy_with_leif=True)
    good = bot.runs_done == 3 and bot.leif_used == 1 and bot.result == 'Xong 3 trận.'
    print('OK  ' if good else 'FAIL', 'mua bằng Leif:', bot.result, f'leif={bot.leif_used}')
    ok &= good

    # 4) giới hạn 1 Leif: mua 1 lần, lần sau Cancel rồi dừng
    win = FakeWindow(energy=0)
    bot, logs = run(win, runs=20, buy_energy_with_leif=True, max_leif=1)
    good = bot.leif_used == 1 and bot.runs_done == 6 and bot.result.startswith('Hết Energy')
    print('OK  ' if good else 'FAIL', 'giới hạn Leif:', bot.result, f'runs={bot.runs_done}')
    ok &= good

    # 5) hiệu ứng chạm che nút Start một lúc rồi màn Ready hiện lại: chỉ được bấm Start một lần mỗi trận
    win = FakeWindow(flicker=True)
    bot, logs = run(win, runs=2)
    starts = sum(1 for st, _ in win.clicks if st == 'ready')
    good = bot.runs_done == 2 and starts == 2
    print('OK  ' if good else 'FAIL', 'Start không bị bấm 2 lần:', bot.result, f'starts={starts}')
    ok &= good

    # 6) màn MVP bỏ qua cú bấm trong 0.7 s đầu (< SETTLE 0.8 s; game thật 26/11: bỏ qua tới ~0.74 s): Confirm chỉ bấm
    # một lần mỗi trận
    win = FakeWindow(result_dead=0.7)
    bot, logs = run(win, runs=2)
    confirms = sum(1 for st, _ in win.clicks if st == 'result')
    good = bot.runs_done == 2 and confirms == 2
    print('OK  ' if good else 'FAIL', 'Confirm không bị bấm 2 lần:', bot.result, f'confirms={confirms}')
    ok &= good

    # 6b) màn MVP bỏ qua cú bấm lâu hơn (1.6 s): bấm lại sau ACT_RETRY, vẫn đi tiếp, không báo lỗi
    win = FakeWindow(result_dead=1.6)
    bot, logs = run(win, runs=2)
    confirms = sum(1 for st, _ in win.clicks if st == 'result')
    good = bot.runs_done == 2 and confirms == 4 and bot.result == 'Xong 2 trận.'
    print('OK  ' if good else 'FAIL', 'Confirm bị bỏ qua thì bấm lại:', bot.result, f'confirms={confirms}')
    ok &= good

    # 7) nhịp + vị trí click ngẫu nhiên: vẫn đủ trận, mọi cú bấm trong nút (FakeWindow.click kiểm tra), có lệch thật
    win = FakeWindow(energy=1)
    t0 = time.time()
    bot, logs = run(win, runs=2, buy_energy_with_leif=True, tap_delay=True, tap_offset=True)
    print(f'     (bật delay: {time.time() - t0:.1f} s cho 2 trận + 1 lần mua Leif)')
    moved = sum(1 for (_, p), r in zip(win.clicks, win.raw_clicks) if (round(r[0]), round(r[1])) != p)
    good = bot.runs_done == 2 and bot.leif_used == 1 and moved >= len(win.clicks) // 2
    print('OK  ' if good else 'FAIL', 'nhịp + vị trí ngẫu nhiên:', bot.result, f'lệch {moved}/{len(win.clicks)} cú bấm')
    ok &= good

    # 8) 2 popup "Tap to close." nối tiếp đè lên màn MVP (như Hero Friendship Level Increase 25/11): đóng cả 2 rồi đi tiếp
    win = FakeWindow(popups=2)
    bot, logs = run(win, runs=2)
    taps = sum(1 for st, _ in win.clicks if st == 'tap_close')
    good = bot.runs_done == 2 and taps == 4 and bot.result == 'Xong 2 trận.'
    print('OK  ' if good else 'FAIL', 'popup Tap to close:', bot.result, f'chạm {taps} lần')
    ok &= good

    # 9) sau trận gặp màn lạ có chuyển động (không đứng yên): dừng sau UNKNOWN_LIMIT, không chờ mãi
    arb.UNKNOWN_LIMIT = 2.0
    win = FakeWindow(animated=True)
    started = time.time()
    bot, logs = run(win, runs=3)
    good = bot.runs_done == 1 and 'không nhận ra' in bot.result and time.time() - started < 20
    print('OK  ' if good else 'FAIL', 'màn lạ có chuyển động:', bot.result.split(' Ảnh:')[0])
    ok &= good

    # 10) chưa chọn supporter (màn Ready không có công tắc AUTO): vẫn chạy, nhắc 1 lần trong log
    saved_ready = FRAMES['ready']
    FRAMES['ready'] = frame('ready_no_supporter_960x540.png')
    win = FakeWindow()
    bot, logs = run(win, runs=2)
    FRAMES['ready'] = saved_ready
    warns = sum('supporter' in m for m in logs)
    good = bot.runs_done == 2 and warns == 1
    print('OK  ' if good else 'FAIL', 'chưa chọn supporter:', bot.result, f'nhắc {warns} lần')
    ok &= good

    # 11) bắt đầu từ màn thông tin bàn đánh: Ready -> (chờ tải supporter) -> Select Team -> Start -> ...
    win = FakeWindow(start='stage')
    bot, logs = run(win, runs=2)
    seq = [s for s, _ in win.clicks]
    good = bot.runs_done == 2 and seq[:3] == ['stage', 'supporter', 'ready'] and 'loading' not in seq
    print('OK  ' if good else 'FAIL', 'bắt đầu từ màn thông tin bàn:', bot.result, seq[:4])
    ok &= good

    # 12) sau Select Team màn xếp đội ở chế độ Quick Battling: bấm nút sấm sét (lệch tối đa ±8) rồi Start, đi tiếp
    win = FakeWindow(quick=True)
    bot, logs = run(win, runs=3, tap_offset=True)
    seq = [s for s, _ in win.clicks]
    good = bot.runs_done == 3 and seq.count('quick') == 1 and seq[seq.index('quick') + 1] == 'ready'
    print('OK  ' if good else 'FAIL', 'tắt Quick Battling:', bot.result, seq[3:7])
    ok &= good

    # 13) popup mời kết bạn sau mỗi trận (dùng supporter): bấm Cancel (không bao giờ Send), đi tiếp
    win = FakeWindow(friend=True)
    bot, logs = run(win, runs=2, tap_offset=True)
    cancels = [p for st, p in win.clicks if st == 'friend']
    good = bot.runs_done == 2 and len(cancels) == 2 and all(p == arb.FRIEND_CANCEL for p in cancels)
    print('OK  ' if good else 'FAIL', 'popup kết bạn -> Cancel:', bot.result, f'Cancel {len(cancels)} lần')
    ok &= good

    # 13b) giới hạn thời gian: hết giờ thì dừng ở màn giữa hai trận (không bấm Start nữa), trận đang đánh vẫn xong
    win = FakeWindow()
    bot, logs = run(win, runs=20, max_minutes=0.01)
    seq = [s for s, _ in win.clicks]
    good = 1 <= bot.runs_done < 20 and bot.result.startswith('Hết 0.01 phút') and seq[-1] != 'ready' \
        and seq.count('ready') == bot.runs_done
    print('OK  ' if good else 'FAIL', 'giới hạn thời gian:', bot.result, f'runs={bot.runs_done}')
    ok &= good

    # 13b2) chạy vô hạn (runs=0): không dừng vì đủ trận, chỉ dừng khi hết Energy; log hiện "X/∞"
    win = FakeWindow(energy=3)
    bot, logs = run(win, runs=0)
    good = bot.runs_done == 3 and bot.result.startswith('Hết Energy') and not bot.done() \
        and bot.total_text() == '∞' and any('3/∞' in m for m in logs) and any('∞ trận' in m for m in logs) \
        and all(p != arb.PE_BUY for _, p in win.clicks)
    print('OK  ' if good else 'FAIL', 'chạy vô hạn:', bot.result, f'runs={bot.runs_done}')
    ok &= good

    # 13c) mất kết nối sau Try again: vòng xoay -> dải báo lỗi (2 lần) -> chạm vào dải -> game về Try again -> chạy tiếp
    arb.CONNECTION_RETAP = 0.5
    win = FakeWindow(conn_taps=2, conn_spin=1.0)
    bot, logs = run(win, runs=2)
    taps = [p for st, p in win.clicks if st == 'connection']
    lost = sum('mất kết nối' in m for m in logs)
    back = sum('kết nối lại: chạy tiếp' in m for m in logs)
    good = bot.runs_done == 2 and bot.result == 'Xong 2 trận.' and len(taps) == 2 and lost == 1 and back == 1
    print('OK  ' if good else 'FAIL', 'mất kết nối -> chạm vào dải, chạy tiếp:', bot.result,
          f'chạm {len(taps)} lần, báo mất {lost}, báo lại {back}')
    ok &= good

    # 13d) không bao giờ kết nối lại được -> dừng sau CONNECTION_WAIT (có ảnh), không bấm gì khác ngoài dải
    arb.CONNECTION_WAIT = 3.0
    win = FakeWindow(conn_taps=99, conn_spin=0.5)
    bot, logs = run(win, runs=2)
    others = [st for st, _ in win.clicks if st not in ('ready', 'clear', 'result', 'try_again', 'connection')]
    good = bot.outcome == 'failed' and 'không kết nối lại' in bot.result and not others
    print('OK  ' if good else 'FAIL', 'không kết nối lại được -> dừng:', bot.result.split(' Ảnh:')[0])
    ok &= good

    # 13e) lỗi -> lưu ~15 giây ảnh gần nhất vào logs/diag/run_*/ (lần 13d vừa rồi), báo trong nhật ký
    folder = os.path.join(arb.DIAG, f'run_{bot.run_id}')
    jpgs = [f for f in os.listdir(folder) if f.endswith('.jpg')] if os.path.isdir(folder) else []
    said = any(folder in m for m in logs)
    good = 2 <= len(jpgs) <= arb.RECENT_FRAMES and said and jpgs == sorted(jpgs)
    print('OK  ' if good else 'FAIL', 'lỗi -> lưu ảnh trước lỗi:', f'{len(jpgs)} ảnh, nhật ký có thư mục: {said}')
    ok &= good
    # save_debug ghi dòng [diag] kèm điểm nhận diện và lưu *_raw.png khi last_raw khác base
    raw_logs = []
    win.last_raw = arb.np.zeros((1080, 1920, 3), arb.np.uint8)
    diag_bot = RepeatBot(win, Settings(runs=1), on_log=lambda m, _l: raw_logs.append(m))
    p = diag_bot.save_debug(arb.np.zeros((arb.BASE_H, arb.BASE_W, 3), arb.np.uint8), 'unknown_screen')
    diag_ok = os.path.isfile(p[:-4] + '_raw.png') and any(
        '[diag] unknown_screen frame=960x540 raw=1920x1080' in m for m in raw_logs)
    print('OK  ' if diag_ok else 'FAIL', 'save_debug ghi [diag] và *_raw.png:', raw_logs[-1:])
    ok &= diag_ok
    # không lỗi thì không lưu
    win = FakeWindow()
    bot, logs = run(win, runs=1)
    good = bot.outcome == 'done' and not os.path.exists(os.path.join(arb.DIAG, f'run_{bot.run_id}'))
    print('OK  ' if good else 'FAIL', 'chạy xong không lỗi -> không lưu ảnh chẩn đoán')
    ok &= good

    # 13f) Tạm dừng giữa trận: đánh xong trận đang dở, dừng ở màn Try again (không bấm gì), Chạy tiếp thì đi tiếp;
    # thời gian tạm dừng không tính vào thời gian chạy
    win = FakeWindow()
    logs = []
    bot = RepeatBot(win, Settings(runs=2), on_log=lambda m, _l: logs.append(m))
    bot.start()
    while not win.clicks or win.clicks[-1][0] != 'ready':
        time.sleep(0.02)
    bot.request_pause()                             # vừa bấm Start trận 1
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

    # 13i) cảnh truyện giữa trận (26/11): bấm Skip rồi Confirm (lệch ngẫu nhiên nhỏ ở nút Skip), đánh tiếp, vẫn tính thắng
    win = FakeWindow(story=True)
    bot, logs = run(win, runs=2, tap_offset=True)
    seq = [s for s, _ in win.clicks]
    good = bot.result == 'Xong 2 trận.' and seq[:4] == ['ready', 'story', 'story_skip', 'clear'] \
        and seq.count('story') == 1
    print('OK  ' if good else 'FAIL', 'cảnh truyện -> Skip, Confirm:', bot.result, seq[:4])
    ok &= good

    # 13h) thua trận 2 (game thật 26/11: màn thua cũng có Try again): dừng hẳn, không bấm Try again, trận 1 vẫn tính
    win = FakeWindow(lose_at=2)
    bot, logs = run(win, runs=3)
    seq = [s for s, _ in win.clicks]
    good = bot.outcome == 'failed' and 'có thể đã thua' in bot.result and bot.runs_done == 1 \
        and seq == ['ready', 'clear', 'result', 'try_again', 'supporter', 'ready']
    print('OK  ' if good else 'FAIL', 'thua trận -> dừng, không bấm Try again:', bot.result.split(' Ảnh:')[0],
          f'runs={bot.runs_done}', seq[-2:])
    ok &= good

    # 13g) cửa sổ game bị thu nhỏ 3 s giữa chừng: chờ (không lỗi, không bấm), mở lại thì chạy tiếp; lúc chờ không tính
    # vào thời gian chạy. STATIC_LIMIT / UNKNOWN_LIMIT ngắn hơn lúc chờ: mốc giờ phải được dời, không báo màn lạ.
    saved_limits = arb.STATIC_LIMIT, arb.UNKNOWN_LIMIT
    arb.STATIC_LIMIT, arb.UNKNOWN_LIMIT = 2.0, 2.0
    win = FakeWindow(minimize=3.0)
    bot, logs = run(win, runs=2)
    arb.STATIC_LIMIT, arb.UNKNOWN_LIMIT = saved_limits
    waits = sum('thu nhỏ' in m for m in logs)
    backs = sum('mở lại: chạy tiếp' in m for m in logs)
    wall = time.time() - bot.started.timestamp()
    good = bot.result == 'Xong 2 trận.' and waits == 1 and backs == 1 and bot.paused_secs >= 2.9 \
        and bot.elapsed() < wall - 2.9
    print('OK  ' if good else 'FAIL', 'game bị thu nhỏ -> chờ rồi chạy tiếp:', bot.result,
          f'chờ {bot.paused_secs:.1f}s, báo {waits}/{backs}')
    ok &= good

    # 13h') bật "Tự mở lại game khi bị thu nhỏ" (09/12): tool tự mở lại cửa sổ (không chờ người dùng), ghi một dòng, chạy
    # tiếp; mặc định tắt (13g chờ như trước)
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

    # 13h'') bật tự mở lại nhưng cửa sổ không chịu mở lại: không báo "đã tự mở lại", chờ người dùng như khi tắt (một
    # dòng, không lặp mỗi giây), thời gian chờ tính như tạm dừng
    win = FakeWindow(minimize=3.0)
    win.restore_fails = True
    bot, logs = run(win, runs=2, auto_restore=True)
    auto = sum('đã tự mở lại' in m for m in logs)
    waits = sum('chờ mở lại' in m for m in logs)
    good = bot.result == 'Xong 2 trận.' and win.restores == 1 and auto == 0 and waits == 1 and bot.paused_secs >= 1.5
    print('OK  ' if good else 'FAIL', 'mở lại không được -> chờ người dùng:', bot.result,
          f'thử mở {win.restores} lần, báo {auto}, chờ {waits}, chờ {bot.paused_secs:.1f}s')
    ok &= good

    # 14) màn lạ đứng yên (giả lập thua trận) -> dừng với lỗi, không bấm gì
    arb.STATIC_LIMIT = 1.0
    win = FakeWindow()
    FRAMES['lost'] = FRAMES['battle']
    old_ready = BUTTONS['ready']
    BUTTONS['ready'] = (arb.START_BTN, 'lost')
    bot, logs = run(win, runs=2)
    BUTTONS['ready'] = old_ready
    good = bot.runs_done == 0 and 'đứng yên' in bot.result and len(win.clicks) == 1
    print('OK  ' if good else 'FAIL', 'màn lạ đứng yên:', bot.result.split(' Ảnh:')[0])
    ok &= good

    # 15) Chế độ Cốt truyện: qua bàn 1 (Try again -> Leave -> Next stage), qua bàn 2 -> đủ 2 bàn dừng;
    # và khi hết bàn mới trong chương (bấm Next stage tên bàn không đổi) -> dừng sạch, không bấm Try again
    orig_stage = FRAMES['stage']
    stage2 = orig_stage.copy()
    cv2.rectangle(stage2, (70, 159), (229, 191), (240, 240, 240), -1)   # tên bàn khác hẳn ở STAGE_TITLE_REGION
    try:
        win = FakeWindow(start='stage')
        win.stage_frames, win.stage_idx = [orig_stage, stage2], 0
        bot, logs = run(win, runs=2, mode='story')
        used_leave = ('try_again', arb.LEAVE_BTN) in win.clicks
        used_next = ('stage', arb.NEXT_STAGE_BTN) in win.clicks
        no_try_again = ('try_again', arb.TRY_AGAIN) not in win.clicks
        good = bot.result == 'Đã qua 2 bàn.' and used_leave and used_next and no_try_again and win.stage_idx == 1
        print('OK  ' if good else 'FAIL', 'Cốt truyện (2 bàn):', bot.result, f'leave={used_leave} next={used_next}')
        ok &= good

        # Bàn cuối chương: chỉ có 1 bàn, bấm Next stage tên bàn không đổi -> dừng hết bàn mới
        FRAMES['stage'] = orig_stage
        win = FakeWindow(start='stage')
        win.stage_frames, win.stage_idx = [orig_stage], 0
        bot, logs = run(win, runs=5, mode='story')
        good = bot.outcome == 'done' and 'Hết bàn mới' in bot.result and bot.runs_done == 1
        print('OK  ' if good else 'FAIL', 'Cốt truyện (hết chương):', bot.result)
        ok &= good
    finally:
        FRAMES['stage'] = orig_stage

    # 16) Giả lập (via_adb = True): gọi prepare(), không chờ chuột thật (cursor_on_game không làm kẹt), đánh xong 1 trận
    win = FakeWindow()
    win.via_adb = True
    prepared = []
    win.prepare = lambda: prepared.append(1) or {'capture': 'MuMu', 'capture_ms': 12, 'touch': 'MaaTouch'}
    win.cursor_on_game = lambda: (500, 300)                             # chuột thật trên cửa sổ: ADB bỏ qua
    bot, logs = run(win, runs=1)
    good = bot.result == 'Xong 1 trận.' and prepared == [1] and any('MaaTouch' in m for m in logs)
    print('OK  ' if good else 'FAIL', 'giả lập (via_adb):', bot.result, f'prepare={prepared}')
    ok &= good

    # 17) Chế độ Cốt truyện gặp bàn View Story: bấm View Story -> Skip -> Confirm -> quay về màn stage -> sang bàn kế
    orig_stage = FRAMES['stage']
    view_stage = frame('stage_info_story_scroll_cleared_960x540.png')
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

    # 18) Friendly Stage: vào trận -> ưu tiên hướng đỏ N -> Clear Portal -> Stop Exploring -> CLEAR -> MVP
    old_ready = BUTTONS['ready']
    try:
        BUTTONS['ready'] = (arb.START_BTN, 'friendly_dir')
        win = FakeWindow(start='ready')
        bot, logs = run(win, runs=1)
        seq = [st for st, _ in win.clicks]
        good = (bot.result == 'Xong 1 trận.'
                and seq == ['ready', 'friendly_dir', 'clear_portal', 'clear_portal_popup', 'clear', 'result'])
        print('OK  ' if good else 'FAIL', 'Friendly Stage (hướng đỏ -> Clear Portal):', bot.result, seq)
        ok &= good
    finally:
        BUTTONS['ready'] = old_ready

    # 19) Hunt / Spirit Altar ("Supporters cannot participate."): vẫn chạy được, nhắc 1 lần trong log
    saved_ready = FRAMES['ready']
    try:
        FRAMES['ready'] = frame('ready_hunt_960x540.png')
        win = FakeWindow()
        bot, logs = run(win, runs=2)
        warns = sum('supporter' in m for m in logs)
        good = bot.runs_done == 2 and warns == 1
        print('OK  ' if good else 'FAIL', 'Hunt không có supporter:', bot.result, f'nhắc {warns} lần')
        ok &= good
    finally:
        FRAMES['ready'] = saved_ready

    # 20) Popup chật kho (Insufficient Inventory) khi bấm Start -> dừng ngay, báo đúng lý do
    FRAMES['inv_full'] = frame('ready_insufficient_hero_inventory_960x540.png')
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

    # 21) Popup Connection Unlocked -> bấm OK rồi chạy tiếp
    FRAMES['connection_unlocked'] = frame('connection_unlocked_960x540.png')
    BUTTONS['connection_unlocked'] = (arb.CONN_UNLOCK_OK, 'try_again')
    old_result = BUTTONS['result']
    try:
        BUTTONS['result'] = (arb.RESULT_CONFIRM, 'connection_unlocked')
        win = FakeWindow()
        bot, logs = run(win, runs=2)
        seq = [st for st, _ in win.clicks]
        good = bot.runs_done == 2 and 'connection_unlocked' in seq
        print('OK  ' if good else 'FAIL', 'Connection Unlocked (bấm OK):', bot.result, seq)
        ok &= good
    finally:
        BUTTONS['result'] = old_result
        BUTTONS.pop('connection_unlocked', None)
        FRAMES.pop('connection_unlocked', None)

    # 22) Màn Story Team: không dừng lỗi, chuyển trạng thái chờ (waiting_reason='story_team') tới khi người dùng qua màn rồi chạy tiếp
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

    # 23) Màn Story Team đã đủ đội hình (không còn ô vàng nháy): không đợi, tự bấm Start Quest luôn
    st_full = frame('ready_story_team_960x540.png').copy()
    cv2.rectangle(st_full, (130, 180), (500, 410), (40, 40, 40), -1)   # xoá các ô vàng trống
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

    # 24) Auto always on: tự bật AUTO trên Ready và trong trận (khi gặp battle_auto_off)
    saved_ready = FRAMES['ready']
    saved_battle = FRAMES['battle']
    saved_every = arb.BATTLE_AUTO_EVERY
    try:
        # giả lập Ready có công tắc AUTO tắt (xoá màu xanh của công tắc bên phải)
        ready_off = saved_ready.copy()
        cv2.rectangle(ready_off, (615, 392), (665, 420), (80, 80, 80), -1)
        FRAMES['ready'] = ready_off
        FRAMES['battle'] = frame('battle_auto_off_960x540.png', GAME_COMMON_CALIB)
        arb.BATTLE_AUTO_EVERY = 0.05
        win = FakeWindow()
        orig_click = win.click
        def click_auto(bx, by, hold=0.12):
            if win.state == 'ready' and abs(bx - 642) <= 15 and abs(by - 406) <= 15:
                FRAMES['ready'] = saved_ready
                return
            if win.state == 'battle' and abs(bx - 845) <= 15 and abs(by - 28) <= 15:
                FRAMES['battle'] = saved_battle
                return
            return orig_click(bx, by, hold=hold)
        win.click = click_auto
        bot = arb.RepeatBot(win, arb.Settings(runs=1, mode='repeat', auto_always_on=True, language='vi'))
        logs = []
        bot.on_log = lambda m, _l: logs.append(m)
        win.battle_until = time.time() + 0.5
        # ép FakeWindow không kết thúc battle quá sớm trước khi kịp bấm AUTO 2 khung hình
        orig_cap = win.capture
        def cap_hold():
            if win.state == 'battle' and FRAMES['battle'] is not saved_battle:
                win.battle_until = time.time() + 0.3
            return orig_cap()
        win.capture = cap_hold
        bot.start()
        bot.thread.join(timeout=15)
        good = (bot.runs_done == 1
                and any('màn Ready đang tắt: đã bật lên' in m for m in logs)
                and any('trong trận đang tắt: đã bật lên' in m for m in logs))
        print('OK  ' if good else 'FAIL', 'Auto always on (Ready + trong trận):', bot.result)
        ok &= good
    finally:
        FRAMES['ready'] = saved_ready
        FRAMES['battle'] = saved_battle
        arb.BATTLE_AUTO_EVERY = saved_every

    # 25) màn Ready vừa fade-in trả auto_check='off' ở khung đầu rồi sang 'no_supporter': không báo giả err_auto_off
    win = FakeWindow()
    orig_auto = arb.Vision.auto_check
    calls = [0]
    def fade_auto(self, im):
        calls[0] += 1
        return 'off' if calls[0] == 1 else 'no_supporter'
    arb.Vision.auto_check = fade_auto
    try:
        bot, _ = run(win, runs=1, auto_always_on=False)
        good = bot.outcome == 'done' and bot.runs_done == 1 and calls[0] >= 2
        print('OK  ' if good else 'FAIL', 'Ready fade-in auto_off guard:', bot.outcome, bot.runs_done, calls[0], bot.result)
        ok &= good
    finally:
        arb.Vision.auto_check = orig_auto

    # 26) màn Ready của trận thứ 2 (trong vòng lặp chính) trả auto_check='off' một lần lúc fade-in rồi sang 'on':
    # chờ AUTO_CONFIRM rồi bấm Start, vẫn đủ 2 trận, không báo giả err_auto_off
    win = FakeWindow()
    later_off = [0]
    def later_fade_auto(self, im):
        if win.battles == 1 and win.state == 'ready' and not later_off[0]:
            later_off[0] = 1
            return 'off'
        return orig_auto(self, im)
    arb.Vision.auto_check = later_fade_auto
    try:
        bot, _ = run(win, runs=2, auto_always_on=False)
        good = bot.outcome == 'done' and bot.runs_done == 2 and later_off[0] == 1
        print('OK  ' if good else 'FAIL', 'Ready fade-in auto_off guard (trận sau):', bot.outcome, bot.runs_done,
              later_off[0], bot.result)
        ok &= good
    finally:
        arb.Vision.auto_check = orig_auto

    # 27) màn MVP bỏ qua cú bấm trong 0.95 s đầu (Steam 14/12: Confirm dẫn về màn chọn bàn bấm ~0.99 s bị bỏ qua 2/3):
    # Cốt truyện chờ SETTLE_RESULT_TO_STAGE (1.0 s) -> Confirm chỉ bấm một lần mỗi bàn
    orig_stage = FRAMES['stage']
    stage2 = orig_stage.copy()
    cv2.rectangle(stage2, (70, 159), (229, 191), (240, 240, 240), -1)
    try:
        win = FakeWindow(start='stage', result_dead=0.95)
        win.stage_frames, win.stage_idx = [orig_stage, stage2], 0
        bot, logs = run(win, runs=2, mode='story')
        confirms = sum(1 for st, _ in win.clicks if st == 'result')
        good = bot.result == 'Đã qua 2 bàn.' and confirms == 2
        print('OK  ' if good else 'FAIL', 'Cốt truyện: Confirm MVP về màn chọn bàn bấm một lần:', bot.result,
              f'confirms={confirms}')
        ok &= good
    finally:
        FRAMES['stage'] = orig_stage

    # 28) Lặp bàn, cùng màn MVP 0.95 s: trận lặp giữ SETTLE 0.8 s (sang Try again: game thật nhận 4/4 ở ~0.99 s, ở đây bị
    # bỏ qua nên bấm lại), chỉ trận cuối (về màn chọn bàn) chờ 1.0 s -> Confirm 2 + 2 + 1
    win = FakeWindow(result_dead=0.95)
    bot, logs = run(win, runs=3)
    confirms = sum(1 for st, _ in win.clicks if st == 'result')
    good = bot.runs_done == 3 and confirms == 5 and bot.result == 'Xong 3 trận.'
    print('OK  ' if good else 'FAIL', 'Lặp bàn: chỉ trận cuối chờ lâu hơn ở màn MVP:', bot.result, f'confirms={confirms}')
    ok &= good

    # 29) wait_for trên giả lập (ADB): khoảng nghỉ giữa hai lần chụp = interval trừ thời gian chụp (như Secret Shop);
    # cửa sổ Steam nghỉ đủ interval; giới hạn chờ giữ nguyên. Đồng hồ giả chỉ tăng trong nap (sleep) và lúc chụp.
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
        bot.adb = adb

        class Win:
            last_capture_ms = capture_ms
        bot.win = Win()

        def grab(timeout=15.0):
            clock.now += capture_ms / 1000.0
            return None
        bot.grab = grab
        arb.time = clock
        try:
            got = bot.wait_for(lambda im: False, timeout)
        finally:
            arb.time = real_time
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
