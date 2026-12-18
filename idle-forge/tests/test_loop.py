"""Chạy vòng lặp của ForgeBot trên cửa sổ game giả (khung hình tổng hợp từ assets/, thêm ảnh thật của calib/ nếu có),
không đụng tới game thật.

python tests/test_loop.py
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from datetime import datetime, timezone

import _common as c  # noqa: E402  (trước forge: log / ảnh lỗi / lịch sử ghi vào thư mục tạm, tự xoá khi thoát)
import forge  # noqa: E402
import i18n  # noqa: E402
from forge import ForgeBot, Settings  # noqa: E402
from i18n import t  # noqa: E402

import numpy as np  # noqa: E402

i18n.set_language('en')

# Thời gian chờ ngắn lại cho bài test (giữ đúng thứ tự lớn nhỏ của bản thật)
forge.POPUP_SETTLE = 0.05
forge.SETTLE_DEFAULT = 0.02
forge.PANEL_HOLD = 0.5
forge.PANEL_MAX_WAIT = 3.0
forge.ACTION_TIMEOUT = 2.0
forge.SELL_TIMEOUT = 2.5
forge.STORAGE_OPEN_WAIT = 0.5
forge.SELL_ALL_WAIT = 0.5     # < sell_delay 1.5 của bài "server chậm": kho đã bán mà chưa đóng thì không bấm lại
forge.UPGRADE_TIMEOUT = 1.5
forge.UNKNOWN_POPUP_WAIT = 1.0
forge.UNKNOWN_WAIT = 1.5
forge.CHALLENGE_WAIT = 3.0
forge.MISSION_SETTLE = 0.3
forge.MISSION_LOOK = 0.1
forge.REQUEST_TIMEOUT = 1.5
forge.TAP_RETRY_WAIT = 0.3
forge.RESULT_RETRY_WAIT = 0.4
forge.MISSION_WAIT = 0.4
forge.CHALLENGE_PRESS_WAIT = 0.4
forge.LOOK_AGAIN = 0.6
RESORT_DELAY = 0.3            # game xếp lại thẻ vừa mua sau ngần ấy giây (< PANEL_HOLD)

# Vùng cấm bấm chép tay độc lập với forge.FORBIDDEN_ZONES (nếu ai sửa bảng của forge thì bài test vẫn bắt được)
MAIN_FORBIDDEN = {'exchange': (34, 452, 135, forge.BASE_H), 'back': (0, 0, 45, 50), 'help': (210, 2, 257, 47),
                  'mission': (730, 44, 955, 145), 'request': (9, 382, 90, 460),
                  'strike': (826, 397, forge.BASE_W, forge.BASE_H),
                  # nút Retry: popup Challenge thua (bên phải Back) và nút tròn góc dưới trái màn đang đánh Challenge
                  'retry_popup': (496, 358, 562, 428), 'retry_run': (61, 459, 122, 525)}
TAP_CLOSE_AT = (forge.BASE_W // 2, 520)     # tâm dòng "Tap to close." (_common.popup_frame)
PANEL_FORBIDDEN = ('back', 'help', 'mission')
RETRY_AREAS = ('retry_popup', 'retry_run')
WINDOWS = []                  # mọi cửa sổ giả đã tạo: cuối bài kiểm không cú bấm nào trúng nút Retry
NOISE = np.random.default_rng(3).integers(0, 255, (forge.BASE_H, forge.BASE_W, 3), dtype=np.uint8)


def near(p, q, tol):
    return abs(p[0] - q[0]) <= tol[0] + 1 and abs(p[1] - q[1]) <= tol[1] + 1


class Card:
    """Thẻ nâng cấp: buys = số lần còn mua được (> 0: nút giá có đồng xu, thêm mũi tên cam khi đủ tiền); hết lượt mua thì
    nút giá hiện `mark`: 'lock' ("Unlocks at Lv. N"), 'complete' ("Upgrade Complete") hoặc None (không vẽ gì)."""
    def __init__(self, cid, buys, level=0, mark='lock'):
        self.id, self.buys, self.level, self.mark = cid, buys, level, mark


# đồng xu / ổ khoá / chữ "Complete" trên nút giá (mẫu, độ dời so với mốc thẻ a, hàng): đo trên ảnh thật (forge.py,
# upgrades_left); mốc a = tâm mũi tên cam - CARD_ANCHOR_DX['arrow'], mũi tên của _common.upgrade_frame ở tâm cx + 46
CARD_MARKS = {'coin': ('price_coin', -12, 460), 'lock': ('upgrade_lock', -7, 461),
              'complete': ('upgrade_complete', 47, 462)}


def card_marks(img, marks):
    """Vẽ lên ảnh bảng Upgrade (_common.upgrade_frame) dấu của từng thẻ trái sang phải ('coin' / 'lock' / 'complete' /
    None), cắt ở mép phải khung như thẻ thứ 6."""
    for i, mark in enumerate(marks[:6]):
        if mark is None:
            continue
        name, dx, y = CARD_MARKS[mark]
        x = c.CARD_X0 + c.CARD_PITCH * i + 46 - forge.CARD_ANCHOR_DX['arrow'] + dx
        tm = c.tmpl(name)
        h, w = tm.shape[:2]
        x1 = min(forge.BASE_W, x + w)
        if x < x1:
            img[y:y + h, x:x1] = tm[:, :x1 - x]
    return img


def dialog_frame(lit):
    """Hộp thoại hỏi lại "Promotion Challenge again?" trên màn đánh Challenge phủ tối (như ảnh 2340 / 2400x1080):
    câu hỏi (mẫu retry_ask) sáng (lit) hoặc đang mờ dần (0.6 lần)."""
    img = c.dim(c.main_frame(run=True, dots=4), 0.35)
    img[214:380, 240:720] = (70, 60, 40)
    tm = c.tmpl('retry_ask').astype(np.float32) * (1.0 if lit else 0.6)
    h, w = tm.shape[:2]
    img[234:234 + h, 466:466 + w] = tm.astype(np.uint8)
    return img


class FakeWindow:
    """Màn Rèn giả. cards: [(mã, số lần còn mua được)] theo thứ tự trái sang phải; mua xong một thẻ thì sau
    RESORT_DELAY giây thẻ đó chuyển xuống cuối danh sách (như game thật 11/12). Challenge như bản ghi 12/12: bấm nút ->
    đếm ngược (màn lạ) -> màn đang đánh ('run') -> popup kết quả theo `outcomes`; thua: Back -> màn đánh thoáng qua ->
    màn Rèn vẫn 4/4; thắng: Confirm -> màn đánh thoáng qua -> popup Promotion Rewards bậc kế tiếp (nút xám), 0/4.
    Mission: `missions` = các mốc (giây) thẻ sáng viền; bấm thẻ lúc sáng -> nhiệm vụ kế tiếp (thẻ đổi hình).
    Request: `request` = nút Request có chấm cam; `request_dots` = hoành độ chấm của các thẻ đã xong trong popup; bấm một
    thẻ đã xong -> nhận hết (hết chấm; nút hết chấm trừ khi `request_stays`); `ignore_request`: game bỏ qua cú bấm thẻ.
    `request_complete`: thẻ 1-4 có dấu "Complete" (mọi thẻ đã nhận; 'flicker': có / không xen kẽ từng khung,
    như lúc đang trượt; 'first': chỉ thẻ 1, như thẻ vừa nhận hiện dấu tại chỗ trước khi dời về cuối); `complete_after`: giá trị request_complete sau lần nhận thứ 1, 2... (hết danh sách: giữ nguyên);
    `request_again` = (giây, chấm): sau mỗi lần nhận, ngần ấy giây sau nút và các thẻ có chấm lại (thẻ khác vừa xong).
    Nâng cấp sau khi thua: cards = [(mã, số lần còn mua được[, dấu khi hết lượt])]; `left` = mã các thẻ có giá mà chưa
    đủ tiền (đồng xu, không mũi tên, nút Upgrade không có mũi tên) tới `money_at` giây (None: không bao giờ);
    `badge_off`: nút Upgrade không bao giờ có mũi tên.
    Retry của popup thua: được bấm chỉ khi đúng thật (retry_ok: đã Back từ lần thắng gần nhất, sau đó đã mở bảng
    Upgrade, không còn thẻ nào có giá); bấm Retry -> trận đánh lại (`retry_to` 'battle'), hoặc màn đánh rồi về màn Rèn
    không có kết quả ('run_main'), hoặc về màn Rèn ngay ('main'); `retry_dialog` 'lit' / 'fade' (mờ `dialog_fade` giây
    rồi sáng) / 'vanish' (tự tắt ngay trước cú bấm Confirm): hộp thoại hỏi lại trước trận (Confirm -> trận, Cancel là
    vi phạm); `drop_retry_taps`: game bỏ qua ngần ấy cú bấm Retry đầu tiên. `win_rearm`: sau khi thắng vẫn 4/4, nút sáng.
    Mọi cú bấm / kéo gửi tới (kể cả cú bị từ chối) đều ghi vào `taps` trước khi kiểm."""

    def __init__(self, state='main', full=False, fever='0', dots=3, lit=False, cards=None, sell_stays=False,
                 sell_delay=0.0, ignore_price=False, ignore_fever=False, after_challenge=1.0, minimize_after_sell=0.0,
                 force_badge=False, frames=None, sell_dialog=False, challenge_result='flow', on_open=None,
                 drop_upgrade_taps=0, blink=False, drop_fever_taps=0, tired_for=0.0, outcomes=('success',),
                 countdown=0.4, run_for=0.8, missions=(), ignore_mission=False, low_stamina_for=0.0,
                 tempt_on_run=False, count=None, cap=380, hide_count=None, keep_count=False, drain_on_fever_tap=0,
                 drain_for=3.0, popup_on=None, request=False, request_dots=(), ignore_request=False,
                 request_stays=False, drop_storage_taps=0, on_storage_drop=None, drop_sell_taps=0, sell_ack_delay=0.0,
                 request_complete=False, complete_after=(), request_again=None, drop_price_taps=0,
                 drop_mission_taps=0, drop_request_taps=0, drop_result_taps=0, on_result_drop=None, result_fade=0.0,
                 linger=0.0, fever_on_press=False, intro_before_press=False, intro_for=0.6, banner_for=0.0,
                 banner_now=0.0, left=(), money_at=None, badge_off=False, retry_to='battle', retry_dialog=None,
                 dialog_fade=0.0, drop_retry_taps=0, win_rearm=False):
        WINDOWS.append(self)
        self.left, self.badge_off = set(left), badge_off
        self.money_at = None if money_at is None else time.time() + money_at
        self.retry_to, self.retry_dialog, self.dialog_fade = retry_to, retry_dialog, dialog_fade
        self.dialog_at = time.time()
        self.drop_retry_taps, self.win_rearm = drop_retry_taps, win_rearm
        # sự thật cho nút Retry: thua (Back) từ lần thắng gần nhất / sau lần Back đó đã mở bảng Upgrade; mọi cú bấm
        # Retry đúng luật ghi vào retry_allowed (bài 31 kiểm mọi cú bấm vào vùng Retry đều nằm trong đó)
        self.lost_since_win = self.checked_since_back = False
        self.retry_allowed = []
        # banner phần thưởng đè lên hai tab của popup Request (chạy thật 13/12): banner_for giây sau mỗi lần nhận,
        # banner_now giây ngay từ đầu (popup đã mở sẵn kèm banner). Mọi cú bấm lúc banner còn hiện là vi phạm
        self.banner_for, self.banner_until = banner_for, time.time() + banner_now
        self.banner_taps = []
        # game bỏ qua ngần ấy cú bấm mua / thẻ Mission / thẻ Request / Back-Confirm của popup kết quả đầu tiên (rồi nhận);
        # on_result_drop(win) chạy sau mỗi cú Back / Confirm bị bỏ qua
        self.drop_price_taps, self.drop_mission_taps = drop_price_taps, drop_mission_taps
        self.drop_request_taps, self.drop_result_taps, self.on_result_drop = drop_request_taps, drop_result_taps, \
            on_result_drop
        # popup kết quả hiện dần trong ngần ấy giây (hàng nút đổi mỗi khung); cú bấm lúc đó bị bỏ qua và ghi vi phạm
        self.result_fade, self.result_at = result_fade, time.time()
        # bấm nút Challenge -> màn Rèn còn hiện thêm ngần ấy giây rồi mới đếm ngược (chạy thật 13/12); fever_on_press:
        # đúng lúc bấm, vòng FEVER đủ 100% (bot vẫn không được bấm FEVER tới khi Challenge xong)
        self.linger, self.fever_on_press = linger, fever_on_press
        # ngay trước cú bấm nút Challenge (lúc bot xem con trỏ chuột), Challenge đã bắt đầu: màn mở đầu (cái đe) trong
        # intro_for giây rồi đếm ngược, màn đánh, kết quả
        self.intro_before_press, self.intro_for = intro_before_press, intro_for
        # game bỏ qua ngần ấy cú bấm ô kho đầu tiên (Xiaomi 12/12); on_storage_drop(win) chạy sau mỗi cú bị bỏ qua
        self.drop_storage_taps, self.on_storage_drop = drop_storage_taps, on_storage_drop
        self.drop_sell_taps = drop_sell_taps    # game bỏ qua ngần ấy cú bấm Sell All đầu tiên
        # cú bấm Sell All được nhận mà ngần ấy giây màn không đổi gì (server chậm, không vòng chờ) rồi mới bán; bấm thêm
        # trong lúc đó thì game bỏ qua và tính là "bấm lại sau khi đã bán"
        self.sell_ack_delay = sell_ack_delay
        self.stocked = True                 # popup kho còn đồ (dòng "N/cap", danh sách); bán xong thì trống
        self.sell_presses = 0               # mọi cú bấm Sell All (kể cả cú bị bỏ qua)
        self.request, self.request_dots = request, tuple(request_dots)
        self.ignore_request, self.request_stays = ignore_request, request_stays
        self.request_complete, self.complete_after = request_complete, list(complete_after)
        self.request_again, self.flicker_frames = request_again, 0
        # popup_on = {việc: (popup, giây)}: lần đầu bấm việc đó, popup đã biết hiện thay cho màn dự kiến sau ngần ấy giây
        # (0: ngay lúc bấm), như Forge Level Up tự hiện khi lò lên cấp (chạy thật 12/12)
        self.popup_on = dict(popup_on or {})
        # dòng "N/cap" trên ô kho: count = số đồ (None = không vẽ, như các bài cũ); hide_count(): đúng thì số bay lên che
        # dòng số (không đọc được); keep_count: sau Sell All số đồ không giảm (bán hỏng)
        self.count, self.cap, self.hide_count, self.keep_count = count, cap, hide_count, keep_count
        self.taps = []                      # (màn, (x, y)) mọi cú bấm / điểm kéo gửi tới, ghi trước khi kiểm vùng cấm
        self.tempt_on_run = tempt_on_run    # vào màn đánh: kho đầy, FEVER 100%, thẻ Mission sáng (bot vẫn không được bấm)
        self.state = state
        self.full, self.fever, self.dots, self.lit = full, fever, dots, lit
        self.cards = [Card(cd[0], cd[1], mark=cd[2] if len(cd) > 2 else 'lock') for cd in (cards or [])]
        self.offset = 0                     # đã kéo danh sách sang phải chưa
        self.sell_stays = sell_stays        # sau Sell All popup kho vẫn mở (phải chạm Tap to close)
        self.sell_delay = sell_delay        # server chậm: popup kho đóng sau ngần ấy giây
        self.ignore_price = ignore_price    # game bỏ qua cú bấm mua
        self.ignore_fever = ignore_fever
        self.after_challenge = after_challenge
        self.minimize_after_sell = minimize_after_sell
        self.frames = frames                # ảnh thật thay cho khung tổng hợp (kịch bản calib)
        self.tired_until = time.time() + tired_for  # Artena mệt tới lúc này: game bỏ qua FEVER
        self.drop_fever_taps = drop_fever_taps  # game bỏ qua ngần ấy cú bấm FEVER đầu tiên (chạy thật 11/12)
        # ngần ấy cú bấm FEVER rơi đúng lúc vòng thể lực cạn (chạy thật 12/12): game bỏ qua, Artena mệt drain_for giây
        self.drain_on_fever_tap, self.drain_for = drain_on_fever_tap, drain_for
        self.blink = blink                  # mũi tên nhấp nháy: ~nửa giây mỗi giây không thấy mũi tên nào (chạy thật 11/12)
        self.drop_upgrade_taps = drop_upgrade_taps  # game bỏ qua ngần ấy cú bấm Upgrade đầu tiên (hoạt cảnh FEVER)
        self.force_badge = force_badge      # nút Upgrade luôn có mũi tên (kể cả khi không thẻ nào mua được)
        self.sell_dialog = sell_dialog      # sau Sell All: một hộp thoại lạ phủ tối lên popup kho
        self.challenge_result = challenge_result    # màn sau khi bấm Challenge: 'flow' (đếm ngược, đánh, kết quả)
        #                                               hoặc 'unknown_tc' (popup lạ, sau after_challenge giây: Level Up)
        self.outcomes = list(outcomes)      # kết quả từng lần đánh Challenge: 'success' / 'failed' (hết: 'success')
        self.countdown, self.run_for = countdown, run_for   # đếm ngược 3-2-1-START (màn lạ), màn đang đánh
        self.after_result = None            # kết quả của lần đánh đang dở
        # Mission: missions = số giây từ lúc nhận nhiệm vụ trước tới lúc nhiệm vụ kế tiếp xong (thẻ sáng viền)
        self.mission_queue = list(missions)
        self.mission_idx = 0
        self.mission_at = time.time() + self.mission_queue[0] if self.mission_queue else None
        self.ignore_mission = ignore_mission    # game bỏ qua cú bấm thẻ Mission
        self.low_until = time.time() + low_stamina_for  # vòng thể lực còn ít (chưa mệt) tới lúc này
        self.times = []                     # thời điểm từng cú bấm (cùng thứ tự với clicks)
        self.on_open = on_open              # gọi khi bảng Upgrade vừa mở (bài test tạm dừng giữa chừng)
        self.clicks = []                    # (màn, việc)
        self.raw = []                       # (màn, (x, y))
        self.violations = []
        self.drags = 0
        self.sells = 0
        self.until = {}                     # việc chờ -> thời điểm
        self.min_until = 0.0
        self.restores = 0
        self._cache = {}
        self.after_back = None

    # --- như GameWindow
    def alive(self):
        return True

    def minimized(self):
        return time.time() < self.min_until

    def restore_no_focus(self):
        self.restores += 1

    def cursor_on_game(self):
        if self.intro_before_press and self.state == 'challenge' and self.lit is True:
            self.intro_before_press = False
            self.after_result = self.outcomes.pop(0) if self.outcomes else 'success'
            self.state = 'intro'
            self.until['intro'] = time.time() + self.intro_for
        if self.retry_dialog == 'vanish' and self.state == 'retry_confirm':
            self.start_battle()                 # hộp thoại tự tắt ngay trước cú bấm Confirm: trận bắt đầu
        return None

    def start_battle(self):
        """Trận Challenge bắt đầu (sau Retry / Confirm của hộp thoại hỏi lại): đếm ngược, màn đánh, kết quả kế tiếp."""
        self.after_result = self.outcomes.pop(0) if self.outcomes else 'success'
        self.state = 'countdown'
        self.until['countdown'] = time.time() + self.countdown

    def affordable(self, card):
        """Đủ tiền mua thẻ này (thẻ trong `left` chỉ đủ tiền từ money_at)."""
        return card.id not in self.left or (self.money_at is not None and time.time() >= self.money_at)

    def retry_ok(self):
        """Sự thật: lúc này được bấm Retry (popup thua, đã Back từ lần thắng gần nhất rồi mở bảng Upgrade, không còn
        thẻ nào có giá)."""
        return self.state == 'challenge_failed' and self.checked_since_back and not any(cd.buys > 0 for cd in self.cards)

    def dialog_lit(self):
        return self.retry_dialog != 'fade' or time.time() >= self.dialog_at + self.dialog_fade

    def fading(self):
        """Popup kết quả còn đang hiện dần."""
        return self.state.startswith('challenge_') and self.state != 'challenge_run' \
            and time.time() - self.result_at < self.result_fade

    def content_width(self):
        return 1280

    @property
    def badge(self):
        if self.badge_off:
            return False
        return self.force_badge or any(card.buys > 0 and self.affordable(card) for card in self.cards)

    def card_view(self, card, dark):
        """(mã, có mũi tên, cấp, dấu) của một thẻ trên bảng: có giá -> đồng xu (+ mũi tên khi đủ tiền và không đang lúc
        mũi tên nhấp nháy mờ); hết lượt mua -> dấu của thẻ."""
        priced = card.buys > 0
        return card.id, priced and self.affordable(card) and not dark, card.level, 'coin' if priced else card.mark

    def visible(self):
        return self.cards[self.offset:self.offset + 6]

    def frame(self):
        if self.frames is not None:
            return self.frames(self)
        dark = self.blink and time.time() % 1.0 < 0.5
        tired = time.time() < self.tired_until
        low = c.STAMINA_LOW if time.time() < self.low_until else None
        glow = self.glowing
        count = False if self.count is None else None if self.hide_count and self.hide_count() \
            else f'{self.count}/{self.cap}'
        complete = self.request_complete
        if complete == 'flicker' and self.state == 'request':
            self.flicker_frames += 1
            complete = self.flicker_frames % 2 == 0
        banner = self.banner_up()
        views = tuple(self.card_view(cd, dark) for cd in self.visible())
        key = (self.state, self.full, self.fever, self.dots, self.lit, self.badge, tired, low, self.mission_idx, glow,
               views, count, self.request, self.request_dots, self.state == 'storage' and self.stocked,
               complete if complete in (True, 'first') else False, banner,
               self.state == 'retry_confirm' and self.dialog_lit())
        if key not in self._cache:
            under = c.main_frame(full=self.full, fever=self.fever, badge=self.badge, dots=self.dots, tired=tired,
                                 stamina=low, mission=self.mission_idx, glow=glow, run=self.state == 'run', count=count,
                                 request=self.request)
            if self.state in ('main', 'run'):       # 'run': màn đang đánh Challenge (vẫn thấy FEVER, Full, Mission)
                img = under
            elif self.state == 'countdown':         # đếm ngược 3-2-1-START: màn lạ toàn phần
                img = NOISE
            elif self.state == 'intro':             # màn mở đầu Challenge: màn Rèn phủ tối, cái đe hồng giữa màn
                img = c.dim(under, 0.4)
                c.paste(img, 'challenge_intro', 450, 272)
            elif self.state == 'upgrade':
                img = card_marks(c.upgrade_frame([vw[:3] for vw in views], under), [vw[3] for vw in views])
            elif self.state == 'retry_confirm':     # hộp thoại hỏi lại sau cú bấm Retry
                img = dialog_frame(self.dialog_lit())
            elif self.state == 'connection':
                img = c.connection_frame()
            elif self.state in ('unknown', 'unknown_tc'):
                img = c.popup_frame('unknown', under, tap_close=self.state == 'unknown_tc')
            elif self.state.startswith('covered_'):         # popup đã biết bị hộp thoại lạ phủ tối lên trên
                img = c.dim(c.popup_frame(self.state[len('covered_'):], under), 0.35)
                img[199:348, 298:656] = (200, 200, 200)
            else:
                img = c.popup_frame(self.state, under, lit=self.lit, request_dots=self.request_dots,
                                    complete_at=c.REQUEST_COMPLETE_ALL if complete is True
                                    else c.REQUEST_COMPLETE_X if complete == 'first' else None, banner=banner)
                if self.state == 'storage' and self.stocked:    # dòng "N/cap" và các ô đồ (bán xong: trống)
                    img[98:116, 446:515] = (60, 60, 60)
                    for y in (130, 210, 290):
                        for x in (210, 400, 590):
                            img[y:y + 64, x:x + 170] = (205, 200, 190)
                            img[y + 4:y + 60, x + 4:x + 60] = (80, 40, 120)
            self._cache[key] = img
        if self.fading():                           # hàng nút của popup kết quả sáng dần (đổi mỗi khung)
            img = self._cache[key].copy()
            k = (time.time() - self.result_at) / self.result_fade
            img[365:415, 390:565] = (img[365:415, 390:565].astype(np.float32) * (0.2 + 0.8 * k)).astype(np.uint8)
            return img
        return self._cache[key]

    def banner_up(self):
        """Banner phần thưởng còn đè lên hai tab của popup Request."""
        return self.state == 'request' and time.time() < self.banner_until

    @property
    def glowing(self):
        """Thẻ Mission đang sáng viền (nhận được thưởng)."""
        return self.mission_at is not None and time.time() >= self.mission_at

    def capture(self):
        now = time.time()
        for wait in ('linger', 'intro'):            # màn Rèn còn hiện / màn mở đầu hết: đếm ngược
            if wait in self.until and now >= self.until[wait]:
                del self.until[wait]
                self.state = 'countdown'
                self.until['countdown'] = now + self.countdown
        if 'countdown' in self.until and now >= self.until['countdown']:
            del self.until['countdown']
            self.state = 'run'
            if self.tempt_on_run:
                self.full, self.fever = True, '100'
                self.mission_queue, self.mission_at = [0], now
            self.until['run'] = now + self.run_for
        if 'run' in self.until and now >= self.until['run']:
            del self.until['run']
            if self.after_result:               # màn đánh xong: popup kết quả
                self.state = 'challenge_' + self.after_result
                self.result_at = now
            else:                               # sau Back / Confirm: hoạt cảnh quay về
                self.state = 'main' if self.after_back == 'failed' else 'challenge'
            self.after_result = None
        if 'ack' in self.until and now >= self.until['ack']:
            del self.until['ack']
            self._sell_now()
        if 'sell' in self.until and now >= self.until['sell']:
            del self.until['sell']
            if self.state == 'storage':
                self.state = 'main'
            if self.minimize_after_sell:
                self.min_until = now + self.minimize_after_sell
        if 'resort' in self.until and now >= self.until['resort']:
            card = self.until.pop('resort_card')
            del self.until['resort']
            self.cards.remove(card)
            self.cards.append(card)
        if 'anim' in self.until and now >= self.until['anim']:
            del self.until['anim']
            self.state = 'levelup'
        if 'popup' in self.until and now >= self.until['popup']:
            del self.until['popup']
            self.state = self.until.pop('popup_state')
        if 'request_again' in self.until and now >= self.until['request_again']:
            del self.until['request_again']         # một thẻ khác vừa xong: nút và thẻ đó có chấm lại
            self.request, self.request_dots = True, tuple(self.request_again[1])
        return self.frame().copy()

    def _sell_now(self):
        """Sell All được nhận: kho trống, hết "Full", rồi popup kho đóng (hoặc vẫn mở / hộp thoại phủ lên)."""
        self.sells += 1
        self.stocked, self.full = False, False
        if self.count is not None and not self.keep_count:
            self.count = 0
        if self.sell_dialog:
            self.state = 'covered_storage'
        elif not self.sell_stays:
            self.until['sell'] = time.time() + self.sell_delay

    def _record(self, what, point):
        self.clicks.append((self.state, what))
        self.raw.append((self.state, point))
        self.times.append(time.time())

    def _check_zone(self, point):
        names = PANEL_FORBIDDEN if self.state == 'upgrade' else MAIN_FORBIDDEN
        for name in names:
            if name == 'mission' and self.state == 'main' and self.glowing:
                continue                        # thẻ Mission sáng viền: được bấm nhận thưởng
            if name == 'request' and self.state == 'main' and self.request:
                continue                        # nút Request có chấm cam: được bấm mở popup để nhận thưởng
            x0, y0, x1, y1 = MAIN_FORBIDDEN[name]
            if x0 <= point[0] < x1 and y0 <= point[1] < y1:
                if name == 'retry_popup' and self.retry_ok():     # chỉ theo sự thật, không theo allow của bot
                    self.retry_allowed.append((self.state, point))
                    continue
                self.violations.append(f'{self.state}: click {point} in {name}')
                raise AssertionError(self.violations[-1])

    def _stray(self, point):
        self.violations.append(f'{self.state}: click {point} is not on a known button')
        raise AssertionError(self.violations[-1])

    def click(self, bx, by, hold=None):
        n = len(self.clicks)
        self._click(bx, by)
        if len(self.clicks) > n and self.clicks[-1][1] in self.popup_on:
            popup, delay = self.popup_on.pop(self.clicks[-1][1])
            if delay:
                self.until['popup'], self.until['popup_state'] = time.time() + delay, popup
            else:
                self.state = popup

    def _click(self, bx, by):
        p = (bx, by)
        self.taps.append((self.state, p))
        if self.banner_up():        # bấm xuyên banner chưa chứng minh là an toàn: game giả không làm gì
            self.banner_taps.append(p)
            self.violations.append(f'request: click {p} while the reward banner covered the tabs')
            return
        self._check_zone(p)
        S = forge.SPREAD
        if self.state == 'main':
            if self.glowing and near(p, forge.MISSION_TAP, S['mission']):
                self._record('mission', p)
                if self.drop_mission_taps > 0:
                    self.drop_mission_taps -= 1
                elif not self.ignore_mission:
                    self.mission_queue.pop(0)
                    self.mission_idx += 1
                    self.mission_at = time.time() + self.mission_queue[0] if self.mission_queue else None
            elif self.request and near(p, forge.REQUEST_TAP, S['request_btn']):
                self._record('request_btn', p)
                self.state = 'request'
            elif near(p, forge.STORAGE_TAP, S['storage']):
                self._record('storage', p)
                if self.drop_storage_taps > 0:
                    self.drop_storage_taps -= 1
                    if self.on_storage_drop:
                        self.on_storage_drop(self)
                    return
                self.state, self.stocked = 'storage', True
            elif near(p, forge.FEVER_TAP, S['fever']):
                self._record('fever', p)
                if self.fever != '100':
                    self.violations.append('FEVER tapped when not at 100%')
                if time.time() >= self.tired_until and self.drain_on_fever_tap > 0:
                    self.drain_on_fever_tap -= 1
                    self.tired_until = time.time() + self.drain_for
                elif time.time() < self.tired_until:
                    self.violations.append('FEVER tapped while Artena is tired')
                elif time.time() < self.low_until:
                    self.violations.append('FEVER tapped while stamina is low')
                elif self.drop_fever_taps > 0:
                    self.drop_fever_taps -= 1
                elif not self.ignore_fever:
                    self.fever = 'active'
            elif near(p, forge.CHALLENGE_LABEL, S['challenge_label']):
                self._record('challenge_label', p)
                self.state = 'challenge'
            elif near(p, forge.UPGRADE_BTN, S['upgrade_btn']):
                self._record('upgrade_btn', p)
                if self.drop_upgrade_taps > 0:
                    self.drop_upgrade_taps -= 1
                    return
                self.state, self.offset = 'upgrade', 0
                if self.lost_since_win:
                    self.checked_since_back = True
                if self.on_open:
                    self.on_open()
            else:
                self._stray(p)
        elif self.state == 'storage':
            if near(p, forge.SELL_ALL, S['sell_all']):
                self._record('sell_all', p)
                self.sell_presses += 1
                if self.sell_presses > forge.MAX_TAP_TRIES:
                    self.violations.append(f'Sell All pressed more than {forge.MAX_TAP_TRIES} times')
                if not self.stocked or 'ack' in self.until:
                    self.violations.append('Sell All pressed again after the sale')
                if 'ack' in self.until:
                    return
                if self.drop_sell_taps > 0:
                    self.drop_sell_taps -= 1
                    return
                if self.sell_ack_delay:
                    self.until['ack'] = time.time() + self.sell_ack_delay
                else:
                    self._sell_now()
            elif near(p, TAP_CLOSE_AT, S['tap_close']):
                self._record('tap_close', p)
                self.state = 'main'
            else:
                self._stray(p)
        elif self.state == 'upgrade':
            if near(p, forge.UPGRADE_CLOSE, S['close_upgrade']):
                self._record('close_upgrade', p)
                self.state = 'main'
                return
            for i, card in enumerate(self.visible()):
                cx = c.CARD_X0 + c.CARD_PITCH * i
                if near(p, (cx + 46 + forge.PRICE_TAP_DX, forge.PRICE_TAP_Y), (8, 6)):
                    self._record(f'buy {card.id}', p)
                    if card.buys <= 0 or not self.affordable(card):
                        self.violations.append(f'bought card {card.id} without an arrow')
                    elif self.drop_price_taps > 0:
                        self.drop_price_taps -= 1
                    elif not self.ignore_price:
                        card.buys -= 1
                        card.level += 1
                        self.until['resort'], self.until['resort_card'] = time.time() + RESORT_DELAY, card
                    return
            self._stray(p)
        elif self.state == 'challenge':
            if near(p, forge.CHALLENGE_BTN, S['challenge_btn']):
                self._record('challenge_btn', p)
                if self.lit is not True:
                    self.violations.append('pressed a Challenge button that is not lit')
                if self.fever_on_press:
                    self.fever = '100'
                if self.challenge_result == 'flow':
                    self.after_result = self.outcomes.pop(0) if self.outcomes else 'success'
                    if self.linger:                 # màn Rèn còn hiện một lúc rồi mới đếm ngược
                        self.state = 'main'
                        self.until['linger'] = time.time() + self.linger
                    else:
                        self.state = 'countdown'
                        self.until['countdown'] = time.time() + self.countdown
                else:
                    self.state, self.dots = self.challenge_result, 0
                    self.until['anim'] = time.time() + self.after_challenge
            elif near(p, TAP_CLOSE_AT, S['tap_close']):
                self._record('tap_close', p)
                self.state = 'main'
            else:
                self._stray(p)
        elif self.state in ('challenge_failed', 'challenge_success') and (self.fading() or self.drop_result_taps > 0) \
                and near(p, forge.BACK_BTN if self.state == 'challenge_failed' else forge.CONFIRM_BTN,
                         S['back_btn' if self.state == 'challenge_failed' else 'confirm_btn']):
            # popup còn đang hiện dần (cú bấm sớm: vi phạm) / game bỏ qua cú bấm: popup y nguyên
            self._record('back' if self.state == 'challenge_failed' else 'confirm', p)
            if self.fading():
                self.violations.append(f'{self.state}: tapped while the popup was still fading in')
            else:
                self.drop_result_taps -= 1
                if self.on_result_drop:
                    self.on_result_drop(self)
        elif self.state == 'challenge_failed':
            if near(p, forge.BACK_BTN, S['back_btn']):
                self._record('back', p)
                self.after_back = 'failed'      # thua: hoạt cảnh rồi về màn Rèn, vẫn 4/4
                self.lost_since_win, self.checked_since_back = True, False
                self.state = 'run'
                self.until['run'] = time.time() + 0.3
            elif near(p, forge.RETRY_BTN, S['retry_btn']):
                self._record('retry', p)
                if self.fading():
                    self.violations.append('challenge_failed: Retry tapped while the popup was still fading in')
                elif self.drop_retry_taps > 0:
                    self.drop_retry_taps -= 1
                elif self.retry_dialog:
                    self.state, self.dialog_at = 'retry_confirm', time.time()
                elif self.retry_to == 'main':   # trận đánh lại không bắt đầu: về màn Rèn
                    self.state = 'main'
                elif self.retry_to == 'run_main':   # màn đánh rồi về màn Rèn, không có popup kết quả
                    self.after_result, self.after_back, self.state = None, 'failed', 'run'
                    self.until['run'] = time.time() + self.run_for
                else:
                    self.start_battle()
            else:
                self._stray(p)
        elif self.state == 'retry_confirm':
            if near(p, forge.RETRY_CONFIRM_BTN, S['retry_confirm']):
                self._record('retry_confirm', p)
                if not self.dialog_lit():
                    self.violations.append('retry_confirm: Confirm tapped while the dialog was fading')
                self.start_battle()
            else:
                self._stray(p)                  # Cancel hay chỗ khác: vi phạm
        elif self.state == 'challenge_success':
            if near(p, forge.CONFIRM_BTN, S['confirm_btn']):
                self._record('confirm', p)
                # thắng: hoạt cảnh rồi popup Promotion Rewards của bậc kế tiếp (nút xám), màn Rèn về 0/4
                self.after_back = 'success'
                self.lost_since_win = self.checked_since_back = False
                self.state = 'run'
                if not self.win_rearm:
                    self.dots, self.lit = 0, False
                self.until['run'] = time.time() + 0.3
            else:
                self._stray(p)
        elif self.state == 'request' and any(x - 50 <= p[0] <= x + 94 and 179 <= p[1] <= 298
                                             for x in self.request_dots):
            # hình món đồ của một thẻ đã xong (thẻ rộng ~145 px, chấm ở góc trên trái ô thưởng, cách tâm thẻ 22 px)
            self._record('request_card', p)
            if self.drop_request_taps > 0:
                self.drop_request_taps -= 1
            elif not self.ignore_request:
                self.request_dots = ()
                self.request = self.request_stays
                if self.complete_after:
                    self.request_complete = self.complete_after.pop(0)
                if self.request_again:
                    self.until['request_again'] = time.time() + self.request_again[0]
                if self.banner_for:
                    self.banner_until = time.time() + self.banner_for
        elif self.state in ('levelup', 'crafting', 'request'):
            if near(p, TAP_CLOSE_AT, S['tap_close']):
                self._record('tap_close', p)
                self.state = 'main'
            else:
                self._stray(p)
        else:
            self._stray(p)

    def drag_h(self, bx0, bx1, by):
        self.taps += [(self.state, (bx0, by)), (self.state, (bx1, by))]
        self._check_zone((bx0, by))
        self._check_zone((bx1, by))
        if self.state != 'upgrade':
            self.violations.append(f'drag on {self.state}')
        self.drags += 1
        self.offset = max(0, len(self.cards) - 5)


def run(win, until=None, timeout=15.0, stop_twice=False, setup=None, vision=None, on_update=None, **cfg):
    """Chạy bot trên `win` tới khi until(win, bot) đúng (hoặc bot tự dừng / hết `timeout` giây), rồi bấm Dừng.
    setup(bot): chạy trước khi bot bắt đầu (đặt sẵn trạng thái, bấm Dừng / Tạm dừng sẵn)."""
    cfg.setdefault('check_every', 0.3)
    logs = []
    bot = ForgeBot(win, Settings(**cfg), on_log=lambda m, _l: logs.append(m), on_update=on_update,
                   vision=vision or VISION)
    if setup:
        setup(bot)
    bot.start()
    deadline = time.time() + timeout
    while bot.thread.is_alive() and time.time() < deadline:
        if until and until(win, bot):
            break
        time.sleep(0.05)
    if bot.thread.is_alive():
        bot.stop()
        if stop_twice:
            bot.stop()
    bot.thread.join(15)
    return bot, logs


VISION = forge.Vision()
results = []


def check(name, ok, detail=''):
    results.append((name, bool(ok), detail))


def acts(win):
    return [w for _, w in win.clicks]


def clean(win):
    return not win.violations


def traced(bot, text):
    try:
        with open(bot.logfile, encoding='utf-8') as f:
            return text in f.read()
    except OSError:
        return False


# 1) Kho đầy: mở kho -> Sell All đúng 1 lần -> popup tự đóng -> hết "Full"; sau đó không bấm gì nữa
win = FakeWindow(full=True)
bot, logs = run(win, until=lambda w, b: b.sold == 1 and w.state == 'main', timeout=10, upgrade=False)
check('sell: storage -> Sell All once', acts(win) == ['storage', 'sell_all'] and bot.sold == 1 and clean(win)
      and bot.outcome == 'stopped', f'{acts(win)} sold={bot.sold} {win.violations} {bot.result}')

# 2) Sau Sell All popup kho vẫn mở: đóng bằng Tap to close (không bấm Sell All lần 2)
win = FakeWindow(full=True, sell_stays=True)
bot, logs = run(win, until=lambda w, b: b.sold == 1, timeout=10, upgrade=False)
check('sell: Storage stays open (sold) -> Tap to close, no second Sell All',
      acts(win) == ['storage', 'sell_all', 'tap_close'] and win.sells == 1 and clean(win),
      f'{acts(win)} {win.violations}')

# 3) Server chậm: popup kho đóng sau 1.5 s -> vẫn chỉ 1 lần Sell All
win = FakeWindow(full=True, sell_delay=1.5)
bot, logs = run(win, until=lambda w, b: b.sold == 1, timeout=10, upgrade=False)
check('sell: slow server -> no second Sell All', win.sells == 1 and bot.sold == 1 and 'tap_close' not in acts(win)
      and clean(win), f'{acts(win)} {bot.result}')

# 3b) Ngưỡng bán (sell_at): đọc dòng "N/cap" trên ô kho, bán khi số đồ >= ngưỡng mà không chờ "Full"
def logged(logs, text):
    return any(text in m for m in logs)


ONLY_SELL = dict(upgrade=False, challenge=False, fever=False, missions=False, claim_requests=False)
win = FakeWindow(count=300)
bot, logs = run(win, timeout=1.5, sell_at=0, **ONLY_SELL)
check('sell_at 0: 300/380 not full -> no tap', acts(win) == [] and bot.sold == 0 and bot.outcome == 'stopped',
      f'{acts(win)} {bot.result}')
win = FakeWindow(count=30)
bot, logs = run(win, until=lambda w, b: b.sold == 1 and w.state == 'main', timeout=10, **ONLY_SELL)
check('sell_at 30 (default): 30/380 -> storage, Sell All once',
      Settings().sell_at == 30 and acts(win) == ['storage', 'sell_all'] and win.sells == 1 and bot.sold == 1
      and clean(win) and logged(logs, t('log_storage_at', n=30, limit=30)) and bot.outcome == 'stopped',
      f'{acts(win)} {logs} {bot.result}')
win = FakeWindow(count=150)
bot, logs = run(win, until=lambda w, b: b.sold == 1 and w.state == 'main', timeout=10, sell_at=100, **ONLY_SELL)
check('sell_at 100: 150/380 -> storage, Sell All once, logged with the count',
      acts(win) == ['storage', 'sell_all'] and win.sells == 1 and bot.sold == 1 and clean(win)
      and logged(logs, t('log_storage_at', n=150, limit=100)) and not logged(logs, t('log_storage_full'))
      and bot.outcome == 'stopped',
      f'{acts(win)} {logs} {bot.result}')
win = FakeWindow(count=99)
bot, logs = run(win, timeout=1.5, sell_at=100, **ONLY_SELL)
check('sell_at 100: 99/380 -> no tap', acts(win) == [] and bot.outcome == 'stopped', f'{acts(win)} {bot.result}')
win = FakeWindow(count=150)
bot, logs = run(win, timeout=1.5, sell=False, sell_at=100, **ONLY_SELL)
check('sell off, sell_at 100: 150/380 -> no tap', acts(win) == [] and bot.outcome == 'stopped', f'{acts(win)}')
win = FakeWindow(count=380)
bot, logs = run(win, timeout=1.5, sell_at=500, **ONLY_SELL)
idle = acts(win) == []
win.full = True
bot, logs = run(win, until=lambda w, b: b.sold == 1 and w.state == 'main', timeout=10, sell_at=500, **ONLY_SELL)
check('sell_at above the capacity: never by count, Full still sells', idle and acts(win) == ['storage', 'sell_all']
      and logged(logs, t('log_storage_full')) and bot.sold == 1, f'{idle} {acts(win)} {logs}')
win = FakeWindow(full=True, count=380)
bot, logs = run(win, until=lambda w, b: b.sold == 1 and w.state == 'main', timeout=10, sell_at=100, **ONLY_SELL)
check('sell_at 100 + Full: logged as full', acts(win) == ['storage', 'sell_all'] and logged(logs, t('log_storage_full'))
      and not logged(logs, 'Storage has'), f'{acts(win)} {logs}')
# số bay lên che dòng số từng đợt (che 0.6 s, thấy 0.6 s): không dừng vì lỗi, chỉ bán khi đọc được, đúng 1 lần Sell All
win = FakeWindow(count=150, hide_count=lambda: int(time.time() / 0.6) % 2 == 0)
bot, logs = run(win, until=lambda w, b: b.sold == 1 and w.state == 'main', timeout=15, sell_at=100, **ONLY_SELL)
check('sell_at: count often covered -> no error, sells once', acts(win) == ['storage', 'sell_all'] and win.sells == 1
      and bot.sold == 1 and bot.outcome == 'stopped' and clean(win), f'{acts(win)} {bot.outcome} {bot.result}')
# số bị che đúng ở ảnh kiểm lại ngay trước cú bấm (12 ảnh đầu: ảnh lẻ bị che): bỏ qua lặng lẽ, không bấm, không lỗi,
# không ghi "bán hết" cho lần bỏ qua; đọc được liền hai ảnh thì bán đúng 1 lần
frames_seen = [0]


def flicker():
    frames_seen[0] += 1
    return frames_seen[0] <= 12 and frames_seen[0] % 2 == 0


skips = []                                          # click() đi nhánh skip: ghi trace "not clicking ..."
real_trace = ForgeBot.trace


def count_trace(self, msg):
    if msg.startswith('not clicking'):
        skips.append(msg)
    return real_trace(self, msg)


ForgeBot.trace = count_trace
try:
    win = FakeWindow(count=150, hide_count=flicker)
    bot, logs = run(win, until=lambda w, b: b.sold == 1 and w.state == 'main', timeout=15, sell_at=100, **ONLY_SELL)
finally:
    ForgeBot.trace = real_trace
check('sell_at: count covered on the check before the tap -> skipped quietly, then sells once',
      skips and acts(win) == ['storage', 'sell_all'] and win.sells == 1 and bot.outcome == 'stopped'
      and frames_seen[0] > 12 and sum('Storage has' in m for m in logs) == 1,
      f'skips={len(skips)} {acts(win)} {bot.outcome} {frames_seen[0]} {logs}')
# số luôn bị che: không bao giờ bán theo ngưỡng, không lỗi
win = FakeWindow(count=150, hide_count=lambda: True)
bot, logs = run(win, timeout=1.5, sell_at=100, **ONLY_SELL)
check('sell_at: count always covered -> no tap, no error', acts(win) == [] and bot.outcome == 'stopped',
      f'{acts(win)} {bot.result}')
# bán xong mà số đồ không giảm: dừng, không bấm Sell All lần hai
win = FakeWindow(count=150, keep_count=True)
bot, logs = run(win, timeout=10, sell_at=100, **ONLY_SELL)
check('sell_at: count not lower after Sell All -> stop, Sell All once', acts(win) == ['storage', 'sell_all']
      and win.sells == 1 and bot.outcome == 'failed' and t('err_sell_not_less', n=150) in bot.result and bot.sold == 0,
      f'{acts(win)} {bot.outcome} {bot.result}')

# 4) Nâng cấp: thẻ trái cùng có mũi tên -> bấm -> thẻ chuyển xuống cuối -> bấm thẻ có mũi tên kế tiếp...; hết mũi
# tên thì kéo sang phải một lần; rồi đóng bảng. Thẻ 7 chỉ thấy sau khi kéo.
cards = [(1, 2), (2, 1), (3, 0), (4, 1), (5, 0), (6, 0), (7, 1)]
win = FakeWindow(cards=cards)
bot, logs = run(win, until=lambda w, b: w.state == 'main' and not w.badge and b.upgrades >= 5, timeout=30)
buys = [w for w in acts(win) if w.startswith('buy')]
check('upgrade: buy every arrow, re-sort, scroll once, close',
      bot.upgrades == 5 and sorted(buys) == ['buy 1', 'buy 1', 'buy 2', 'buy 4', 'buy 7'] and win.drags == 1
      and acts(win)[0] == 'upgrade_btn' and acts(win)[-1] == 'close_upgrade' and not win.badge and clean(win),
      f'{acts(win)} drags={win.drags} upgrades={bot.upgrades} {win.violations} {bot.result}')
check('upgrade: no tap on a card without arrow', not any('without an arrow' in x for x in win.violations))

# 5) Nút mua không có tác dụng: thẻ y nguyên thì bấm lại, cú thứ MAX_TAP_TRIES vẫn không đổi thì dừng
win = FakeWindow(cards=[(1, 3), (2, 1)], ignore_price=True)
bot, logs = run(win, timeout=25)
buys = [w for w in acts(win) if w.startswith('buy')]
check(f'upgrade: tap with no effect -> tapped again while the card is unchanged, stop after {forge.MAX_TAP_TRIES}',
      bot.outcome == 'failed' and t('err_upgrade_no_change', n=forge.MAX_TAP_TRIES) in bot.result
      and buys == ['buy 1'] * forge.MAX_TAP_TRIES and clean(win)
      and traced(bot, f'upgrade card tap ignored, tapping again (try {forge.MAX_TAP_TRIES}/{forge.MAX_TAP_TRIES})'),
      f'{acts(win)} {bot.result}')
# game bỏ qua 2 cú bấm mua đầu: bấm lại tới khi thẻ đổi, chỉ đếm 1 lần mua
win = FakeWindow(cards=[(1, 1)], drop_price_taps=2)
bot, logs = run(win, until=lambda w, b: w.state == 'main' and b.upgrades >= 1, timeout=25)
check('upgrade: buy tap ignored twice -> 3 taps, card bought once, no error',
      [w for w in acts(win) if w.startswith('buy')] == ['buy 1'] * 3 and bot.upgrades == 1
      and bot.outcome == 'stopped' and clean(win), f'{acts(win)} {bot.result}')

# 6) Không có thẻ mua được dù nút Upgrade có mũi tên: mở bảng, kéo xem 1 lần, đóng, chờ UPGRADE_COOLDOWN (không mở lại)
win = FakeWindow(cards=[(1, 0), (2, 0)], force_badge=True)
bot, logs = run(win, timeout=2.5)
check('upgrade: nothing buyable -> open once, close, cool down',
      acts(win) == ['upgrade_btn', 'close_upgrade'] and win.drags == 1 and clean(win), f'{acts(win)} {bot.result}')

# 6b) Game bỏ qua cú bấm Upgrade đầu (chạy thật 11/12: ngay sau khi bật FEVER): bấm lại rồi mua tiếp
win = FakeWindow(cards=[(1, 1)], drop_upgrade_taps=1)
bot, logs = run(win, until=lambda w, b: w.state == 'main' and b.upgrades >= 1, timeout=15)
check('upgrade: first Upgrade tap ignored -> tap again, then buy',
      acts(win)[:3] == ['upgrade_btn', 'upgrade_btn', 'buy 1'] and bot.upgrades == 1 and clean(win),
      f'{acts(win)} {bot.result}')

# 6c) Game bỏ qua mọi cú bấm Upgrade: bấm MAX_TAP_TRIES lần rồi dừng báo lỗi (không bấm thêm)
win = FakeWindow(cards=[(1, 1)], drop_upgrade_taps=99)
bot, logs = run(win, timeout=25)
check(f'upgrade: Upgrade tap always ignored -> {forge.MAX_TAP_TRIES} taps, then stop',
      acts(win) == ['upgrade_btn'] * forge.MAX_TAP_TRIES and bot.outcome == 'failed'
      and t('err_no_effect', what='Upgrade', n=forge.MAX_TAP_TRIES) in bot.result, f'{acts(win)} {bot.result}')

# 6c2) Game bỏ qua cú bấm ô kho (Xiaomi 12/12): sau STORAGE_OPEN_WAIT vẫn màn Rèn, vẫn cần bán -> bấm lại
STORAGE_RETAP = 'storage tap ignored, tapping again'
win = FakeWindow(count=150, drop_storage_taps=1)
bot, logs = run(win, until=lambda w, b: b.sold == 1 and w.state == 'main', timeout=15, sell_at=100, **ONLY_SELL)
check('sell: first storage tap ignored -> tap again, Sell All once, logged once',
      acts(win) == ['storage', 'storage', 'sell_all'] and win.sells == 1 and bot.sold == 1 and clean(win)
      and bot.outcome == 'stopped' and sum('Storage has' in m for m in logs) == 1
      and traced(bot, f'{STORAGE_RETAP} (try 2/{forge.MAX_TAP_TRIES})'), f'{acts(win)} {bot.result} {logs}')
win = FakeWindow(full=True, drop_storage_taps=3)
bot, logs = run(win, until=lambda w, b: b.sold == 1 and w.state == 'main', timeout=20, **ONLY_SELL)
check('sell: storage tap ignored 3 times -> 4 taps, Sell All once, no error',
      acts(win) == ['storage'] * 4 + ['sell_all'] and bot.sold == 1 and bot.outcome == 'stopped' and clean(win),
      f'{acts(win)} {bot.result}')
win = FakeWindow(full=True, drop_storage_taps=99)
bot, logs = run(win, timeout=25, **ONLY_SELL)
check(f'sell: storage tap always ignored -> {forge.MAX_TAP_TRIES} taps, then stop (no effect)',
      acts(win) == ['storage'] * forge.MAX_TAP_TRIES and bot.outcome == 'failed'
      and t('err_no_effect', what=t('what_storage'), n=forge.MAX_TAP_TRIES) in bot.result
      and bot.sold == 0, f'{acts(win)} {bot.result}')
# sau cú bấm bị bỏ qua, số đồ đã ít hơn ngưỡng / bị che: không bấm lại, không lỗi
for name, change in (('lower', lambda w: setattr(w, 'count', 50)),
                     ('covered', lambda w: setattr(w, 'hide_count', lambda: True))):
    win = FakeWindow(count=150, drop_storage_taps=1, on_storage_drop=change)
    bot, logs = run(win, timeout=2.5, sell_at=100, **ONLY_SELL)
    check(f'sell: storage tap ignored, count now {name} -> no second tap, no error',
          acts(win) == ['storage'] and bot.outcome == 'stopped' and bot.sold == 0
          and not traced(bot, STORAGE_RETAP)
          and traced(bot, 'storage no longer due after the ignored tap: not selling now'),
          f'{acts(win)} {bot.outcome} {bot.result}')
# trong lúc cú bấm ô kho bị bỏ qua, Forge Level Up tự hiện: không bấm lại, vòng chính đóng popup rồi mở kho lại
win = FakeWindow(full=True, drop_storage_taps=1, popup_on={'storage': ('levelup', 0.2)})
bot, logs = run(win, until=lambda w, b: b.sold == 1 and w.state == 'main', timeout=15, **ONLY_SELL)
check('sell: storage tap ignored, Level Up shows -> no second tap, close it, open Storage again',
      acts(win) == ['storage', 'tap_close', 'storage', 'sell_all'] and bot.sold == 1 and bot.outcome == 'stopped'
      and clean(win) and not traced(bot, STORAGE_RETAP), f'{acts(win)} {bot.result}')
# bấm Dừng (lần 1) lúc đang chờ kho sau cú bấm bị bỏ qua: chưa mở gì -> không bấm lại, không lỗi
win = FakeWindow(full=True, drop_storage_taps=1)
bot, logs = run(win, until=lambda w, b: acts(w) == ['storage'], timeout=15, **ONLY_SELL)
check('sell: Stop while the ignored storage tap is waited for -> no second tap, no error',
      acts(win) == ['storage'] and bot.outcome == 'stopped' and bot.sold == 0
      and traced(bot, 'storage did not open and Stop was pressed: not tapping again'), f'{acts(win)} {bot.result}')
# kho mở muộn, đúng lúc kiểm trước cú bấm thứ 2: không bấm lại, bán bình thường
_trace = ForgeBot.trace
win = FakeWindow(full=True, drop_storage_taps=1)


def _open_late(self, msg, _w=win):
    _trace(self, msg)
    if msg.startswith(STORAGE_RETAP) and _w.state == 'main':
        _w.state, _w.stocked = 'storage', True


ForgeBot.trace = _open_late
try:
    bot, logs = run(win, until=lambda w, b: b.sold == 1 and w.state == 'main', timeout=15, **ONLY_SELL)
finally:
    ForgeBot.trace = _trace
check('sell: Storage opens late, right at the second tap check -> no second tap, sells',
      acts(win) == ['storage', 'sell_all'] and bot.sold == 1 and bot.outcome == 'stopped' and clean(win),
      f'{acts(win)} {bot.result}')

# 6c3) Game bỏ qua cú bấm Sell All: suốt SELL_ALL_WAIT kho y nguyên -> bấm lại; tối đa MAX_TAP_TRIES lần
SELL_RETAP = 'Sell All tap ignored, tapping again'
SELLS_MAX = ['storage'] + ['sell_all'] * forge.MAX_TAP_TRIES + ['tap_close']
win = FakeWindow(full=True, drop_sell_taps=1)
bot, logs = run(win, until=lambda w, b: b.sold == 1 and w.state == 'main', timeout=15, **ONLY_SELL)
check('sell: first Sell All press ignored -> press again, sold',
      acts(win) == ['storage', 'sell_all', 'sell_all'] and win.sells == 1 and bot.sold == 1 and clean(win)
      and traced(bot, f'{SELL_RETAP} (try 2/{forge.MAX_TAP_TRIES})'), f'{acts(win)} {win.violations} {bot.result}')
win = FakeWindow(full=True, drop_sell_taps=3)
bot, logs = run(win, until=lambda w, b: b.sold == 1 and w.state == 'main', timeout=20, **ONLY_SELL)
check('sell: Sell All ignored 3 times -> 4 presses, sold once, no error',
      acts(win) == ['storage'] + ['sell_all'] * 4 and win.sells == 1 and bot.sold == 1 and bot.outcome == 'stopped'
      and clean(win), f'{acts(win)} {win.violations} {bot.result}')
win = FakeWindow(count=150, drop_sell_taps=99)
bot, logs = run(win, timeout=25, sell_at=100, **ONLY_SELL)
check(f'sell: Sell All always ignored -> {forge.MAX_TAP_TRIES} presses, close Storage, stop (count not lower)',
      acts(win) == SELLS_MAX and win.sell_presses == forge.MAX_TAP_TRIES and bot.sold == 0
      and bot.outcome == 'failed' and t('err_sell_not_less', n=150) in bot.result and clean(win),
      f'{acts(win)} {win.violations} {bot.result}')
win = FakeWindow(full=True, drop_sell_taps=99)
bot, logs = run(win, timeout=25, **ONLY_SELL)
check(f'sell: Sell All always ignored (Full) -> stop with "still full", {forge.MAX_TAP_TRIES} presses',
      acts(win) == SELLS_MAX and win.sell_presses == forge.MAX_TAP_TRIES
      and bot.outcome == 'failed' and t('err_sell_failed') in bot.result and clean(win),
      f'{acts(win)} {win.violations} {bot.result}')
# Sell All có tác dụng mà kho chưa đóng (server chậm / kho vẫn mở / số không giảm): không bấm lại
for name, kw in (('slow server', dict(sell_delay=1.5)), ('stays open', dict(sell_stays=True))):
    win = FakeWindow(full=True, **kw)
    bot, logs = run(win, until=lambda w, b: b.sold == 1 and w.state == 'main', timeout=15, **ONLY_SELL)
    check(f'sell: Sell All took effect ({name}) -> no second press',
          win.sell_presses == 1 and bot.sold == 1 and clean(win)
          and not traced(bot, SELL_RETAP), f'{acts(win)} {bot.result}')
# Sell All được nhận mà màn chưa đổi gì một lúc (server chậm): trong SELL_ALL_WAIT thì không bấm lại; lâu hơn thì bị bấm
# lần 2 (giới hạn đã biết, chưa đo trên điện thoại; game bỏ qua cú đó)
win = FakeWindow(full=True, sell_ack_delay=forge.SELL_ALL_WAIT * 0.5)
bot, logs = run(win, until=lambda w, b: b.sold == 1 and w.state == 'main', timeout=15, **ONLY_SELL)
check('sell: Sell All taken, screen unchanged < SELL_ALL_WAIT -> no second press',
      acts(win) == ['storage', 'sell_all'] and win.sell_presses == 1 and bot.sold == 1 and clean(win),
      f'{acts(win)} {win.violations} {bot.result}')
win = FakeWindow(full=True, sell_ack_delay=forge.SELL_ALL_WAIT * 2)
bot, logs = run(win, until=lambda w, b: b.sold == 1 and w.state == 'main', timeout=15, **ONLY_SELL)
check('sell: Sell All taken, screen unchanged > SELL_ALL_WAIT -> second press (known limit)',
      acts(win) == ['storage', 'sell_all', 'sell_all'] and win.sell_presses == 2 and win.sells == 1 and bot.sold == 1
      and win.violations == ['Sell All pressed again after the sale'], f'{acts(win)} {win.violations} {bot.result}')
# SELL_TIMEOUT tính từ cú bấm Sell All cuối: luôn bị bỏ qua -> Tap to close sau cú cuối đúng SELL_TIMEOUT
win = FakeWindow(full=True, drop_sell_taps=99)
bot, logs = run(win, timeout=25, **ONLY_SELL)
names = acts(win)
gap = (win.times[len(names) - 1 - names[::-1].index('tap_close')]
       - win.times[len(names) - 1 - names[::-1].index('sell_all')]) if 'tap_close' in names else -1
check('sell: forge waited for SELL_TIMEOUT from the last Sell All press',
      forge.SELL_TIMEOUT <= gap < forge.SELL_TIMEOUT + 1.0, f'{names} gap={gap:.2f}')

# 6d) Mũi tên nhấp nháy (chạy thật 11/12: lúc mờ nhất không khớp mẫu): vẫn mua hết, không dừng vì "màn hình đã đổi"
win = FakeWindow(cards=[(1, 2), (2, 1), (3, 0)], blink=True)
bot, logs = run(win, until=lambda w, b: w.state == 'main' and not w.badge and b.upgrades >= 3, timeout=40)
check('upgrade: blinking arrows -> still buys all 3, then closes',
      bot.upgrades == 3 and acts(win)[-1] == 'close_upgrade' and not win.badge and clean(win),
      f'{acts(win)} upgrades={bot.upgrades} {bot.result}')

# 6e) Danh sách thẻ xếp lại giữa lúc bảng đứng yên và ảnh kiểm ngay trước cú bấm (chạy thật 12/12: thẻ sáng chuyển lên
#     đầu, cả hàng trượt một thẻ): không bấm chỗ cũ, không dừng, xem lại rồi mua đúng thẻ có mũi tên. Trượt mãi (mỗi lần
#     bảng đứng yên lại trượt tiếp) thì sau UPGRADE_MOVED_RETRIES lần xem lại vẫn dừng "màn hình đã đổi" như cũ.
real_settle = ForgeBot.settle


def shift_after_settle(win, times):
    """Sau mỗi lần settle() trả về ảnh bảng Upgrade (tối đa `times` lần), thẻ cuối danh sách (không mua được) chuyển lên
    đầu: thẻ có mũi tên trượt sang phải một chỗ trước ảnh kiểm của cú bấm."""
    left = [times]

    def settle(self, state, region, timeout=None):
        img = real_settle(self, state, region) if timeout is None else real_settle(self, state, region, timeout)
        if self.win is win and img is not None and state == 'upgrade' and left[0] > 0:
            left[0] -= 1
            win.cards.insert(0, win.cards.pop())
        return img
    return settle


ForgeBot.settle = shift_after_settle(win := FakeWindow(cards=[(1, 1), (2, 1), (3, 0)]), 1)
try:
    bot, logs = run(win, until=lambda w, b: w.state == 'main' and not w.badge and b.upgrades >= 2, timeout=30)
finally:
    ForgeBot.settle = real_settle
buys = [w for w in acts(win) if w.startswith('buy')]
check('upgrade: cards move before the tap -> no tap at the old point, no stop, look again and buy',
      bot.upgrades == 2 and sorted(buys) == ['buy 1', 'buy 2'] and acts(win)[-1] == 'close_upgrade'
      and t('err_screen_changed', what=t('what_upgrade_card')) not in (bot.result or '') and clean(win)
      and traced(bot, 'upgrade cards moved before the tap: looking again'),
      f'{acts(win)} upgrades={bot.upgrades} {win.violations} {bot.result}')

ForgeBot.settle = shift_after_settle(win := FakeWindow(cards=[(1, 1), (2, 0), (3, 0), (4, 0), (5, 0)]), 99)
try:
    bot, logs = run(win, timeout=20)
finally:
    ForgeBot.settle = real_settle
log_text = open(bot.logfile, encoding='utf-8').read() if os.path.exists(bot.logfile) else ''
check(f'upgrade: cards keep moving -> {forge.UPGRADE_MOVED_RETRIES} looks again, then stop (screen changed), no buy',
      bot.outcome == 'failed' and t('err_screen_changed', what=t('what_upgrade_card')) in bot.result
      and acts(win) == ['upgrade_btn'] and bot.upgrades == 0 and clean(win)
      and log_text.count('upgrade cards moved before the tap: looking again') == forge.UPGRADE_MOVED_RETRIES,
      f'{acts(win)} {win.violations} {bot.result} moved={log_text.count("upgrade cards moved")}')

# 7) FEVER 100%: bấm 1 lần, Fever bật
win = FakeWindow(fever='100')
bot, logs = run(win, until=lambda w, b: b.fevers == 1, timeout=10, upgrade=False)
check('fever: 100% -> tap once', acts(win) == ['fever'] and bot.fevers == 1 and win.fever == 'active' and clean(win),
      f'{acts(win)} {bot.result}')

# 8) FEVER < 100% / đang Fever: không bấm
for fever in ('0', 'active'):
    win = FakeWindow(fever=fever)
    bot, logs = run(win, timeout=1.2, upgrade=False)
    check(f'fever {fever}: no tap', acts(win) == [] and bot.outcome == 'stopped', f'{acts(win)} {bot.result}')

# 9) Bấm FEVER không có tác dụng: bấm lại tới MAX_TAP_TRIES lần, rồi dừng
win = FakeWindow(fever='100', ignore_fever=True)
bot, logs = run(win, timeout=25, upgrade=False)
check(f'fever: no effect -> {forge.MAX_TAP_TRIES} taps, then stop', acts(win) == ['fever'] * forge.MAX_TAP_TRIES
      and bot.outcome == 'failed' and bot.fevers == 0
      and t('err_fever_no_effect', n=forge.MAX_TAP_TRIES) in bot.result, f'{acts(win)} {bot.result}')

# 9b) Game bỏ qua cú bấm FEVER đầu (chạy thật 11/12): bấm lại, Fever bật, chỉ đếm 1 lần
win = FakeWindow(fever='100', drop_fever_taps=1)
bot, logs = run(win, until=lambda w, b: b.fevers == 1, timeout=12, upgrade=False)
check('fever: first tap ignored -> tap again, counted once', acts(win) == ['fever', 'fever'] and bot.fevers == 1
      and win.fever == 'active' and clean(win), f'{acts(win)} {bot.result}')
win = FakeWindow(fever='100', drop_fever_taps=3)
bot, logs = run(win, until=lambda w, b: b.fevers == 1, timeout=20, upgrade=False)
check('fever: tap ignored 3 times -> 4 taps, counted once, no error', acts(win) == ['fever'] * 4 and bot.fevers == 1
      and win.fever == 'active' and bot.outcome == 'stopped' and clean(win), f'{acts(win)} {bot.result}')

# 9c) FEVER đủ nhưng Artena mệt 2 s (chạy thật 11/12): không bấm lúc mệt, hồi xong thì bấm 1 lần
win = FakeWindow(fever='100', tired_for=2.0)
t0 = time.time()
bot, logs = run(win, until=lambda w, b: b.fevers == 1, timeout=12, upgrade=False)
check('fever: wait while Artena is tired, then tap once', acts(win) == ['fever'] and bot.fevers == 1
      and win.fever == 'active' and not win.violations and time.time() - t0 < 6, f'{acts(win)} {win.violations} {bot.result}')

# 9d) Vòng thể lực cạn đúng lúc bấm FEVER (chạy thật 12/12): game bỏ qua, Artena mệt một lúc trong 2 s chờ (ở đây 2 lần,
#     mỗi lần hồi lại trước khi hết 2 s): không dừng, Artena hồi thì bấm lại, Fever bật, đếm 1 lần
win = FakeWindow(fever='100', drain_on_fever_tap=2, drain_for=1.5)
bot, logs = run(win, until=lambda w, b: b.fevers == 1, timeout=20, upgrade=False)
gaps = [b - a for a, b in zip(win.times, win.times[1:])]
check('fever: ring drains as the tap lands -> no stop, tap again once rested',
      acts(win) == ['fever', 'fever', 'fever'] and bot.fevers == 1 and win.fever == 'active' and bot.outcome == 'stopped'
      and all(g >= forge.FEVER_CONFIRM for g in gaps) and clean(win), f'{acts(win)} {gaps} {win.violations} {bot.result}')

# 9e) Game bỏ qua FEVER vì Artena mệt 3 lần liên tiếp: dừng báo lỗi (không bấm mãi)
for drain in (1.5, 3.0):
    win = FakeWindow(fever='100', drain_on_fever_tap=9, drain_for=drain)
    bot, logs = run(win, timeout=30, upgrade=False)
    gaps = [b - a for a, b in zip(win.times, win.times[1:])]
    check(f'fever: ignored while tired 3 times in a row ({drain} s) -> stop',
          acts(win) == ['fever', 'fever', 'fever'] and bot.outcome == 'failed' and bot.fevers == 0
          and t('err_fever_ignored_tired', n=forge.FEVER_TIRED_MISSES) in bot.result
          and 'Fever did not start' not in bot.result and all(g >= drain for g in gaps) and clean(win),
          f'{acts(win)} {gaps} {win.violations} {bot.result}')

# 9f) Cú bấm đầu bị bỏ qua lúc Artena khoẻ, rồi Artena mệt ngay trước cú bấm thứ hai: không bấm, tính là 1 lần bỏ qua
#     vì mệt; 3 vòng như vậy liên tiếp thì dừng (không bấm FEVER mỗi vòng mãi mãi)
_orig_trace = forge.ForgeBot.trace


def _tired_before_second_tap(self, msg):
    if msg.startswith('FEVER tap ignored, tapping again'):
        self.win.tired_until = time.time() + 1.5
    _orig_trace(self, msg)


forge.ForgeBot.trace = _tired_before_second_tap
try:
    win = FakeWindow(fever='100', drop_fever_taps=9)
    bot, logs = run(win, timeout=30, upgrade=False)
finally:
    forge.ForgeBot.trace = _orig_trace
check('fever: ignored while rested, then tired before the second tap, 3 times -> stop',
      acts(win) == ['fever', 'fever', 'fever'] and bot.outcome == 'failed' and bot.fevers == 0
      and t('err_fever_ignored_tired', n=forge.FEVER_TIRED_MISSES) in bot.result
      and 'Fever did not start' not in bot.result and clean(win), f'{acts(win)} {win.violations} {bot.result}')

def during_run(win):
    """Cú bấm gửi tới lúc đang đếm ngược / đang đánh Challenge, kể cả cú bị từ chối (phải rỗng)."""
    return [(st, p) for st, p in win.taps if st in ('countdown', 'run', 'intro')]


def in_retry(p):
    return any(MAIN_FORBIDDEN[z][0] <= p[0] < MAIN_FORBIDDEN[z][2] and MAIN_FORBIDDEN[z][1] <= p[1] < MAIN_FORBIDDEN[z][3]
               for z in RETRY_AREAS)


# 10) Challenge 4/4 + nút sáng: mở popup, bấm Challenge 1 lần, đếm ngược + đánh (không bấm gì, kể cả FEVER 100% / kho
# đầy / thẻ Mission sáng trên màn đánh), thắng -> Confirm 1 lần, đóng popup Promotion Rewards của bậc kế tiếp
win = FakeWindow(dots=4, lit=True, countdown=0.6, run_for=1.5)
bot, logs = run(win, until=lambda w, b: b.challenges == 1 and w.state == 'main', timeout=12, upgrade=False)
check('challenge lit: open, press once, wait, Confirm once, close the next-tier popup',
      acts(win) == ['challenge_label', 'challenge_btn', 'confirm', 'tap_close'] and bot.challenges == 1
      and bot.challenge_fails == 0 and not during_run(win) and clean(win) and bot.outcome == 'stopped'
      and any(t('log_challenge_won', n=1) in m for m in logs), f'{acts(win)} {win.violations} {bot.result}')
check('challenge: popup after the win was the next tier (button off), closed once',
      [st for st, w in win.clicks if w == 'tap_close'] == ['challenge'] and win.dots == 0, str(win.clicks))

# 10b) Thua: Back đúng 1 lần (không bao giờ Retry), không đánh lại trước CHALLENGE_RETRY; hết thời gian chờ (không còn
# mũi tên Upgrade) thì đánh lại 1 lần, lần này thắng
saved_retry = forge.CHALLENGE_RETRY
forge.CHALLENGE_RETRY = 2.0
try:
    win = FakeWindow(dots=4, lit=True, outcomes=('failed', 'success'))
    bot, logs = run(win, until=lambda w, b: b.challenges == 1 and w.state == 'main', timeout=20, upgrade=False)
    a = acts(win)
    gap = (win.times[a.index('challenge_label', 1)] - win.times[a.index('back')]) if a.count('challenge_label') > 1 \
        else None
    check('challenge failed: Back once, wait CHALLENGE_RETRY, try again once and win',
          a == ['challenge_label', 'challenge_btn', 'back', 'challenge_label', 'challenge_btn', 'confirm', 'tap_close']
          and bot.challenge_fails == 1 and bot.challenges == 1 and gap is not None and gap >= forge.CHALLENGE_RETRY
          and not during_run(win) and clean(win)
          and any(t('log_challenge_lost', n=1, streak=1, secs='2') in m for m in logs),
          f'{a} gap={gap} fails={bot.challenge_fails} {win.violations} {bot.result}')

    # 10c) Thua khi nút Upgrade còn mũi tên mà tắt việc nâng cấp: không chờ mũi tên (sẽ chờ mãi), quá CHALLENGE_RETRY thì
    # đánh lại đúng 1 lần
    win = FakeWindow(dots=4, lit=True, outcomes=('failed', 'failed'), force_badge=True)
    bot, logs = run(win, until=lambda w, b: b.challenge_fails == 2 and w.state == 'main', timeout=25, upgrade=False)
    a = acts(win)
    gap = [tm for tm, w in zip(win.times, a) if w == 'challenge_label']
    check('challenge failed, upgrades off: retried once after CHALLENGE_RETRY even with the Upgrade arrow, never Retry',
          a.count('back') == 2 and a.count('challenge_label') == 2 and len(gap) == 2 and 'retry' not in a
          and gap[1] - win.times[a.index('back')] >= forge.CHALLENGE_RETRY and bot.challenge_fails == 2
          and bot.challenges == 0 and clean(win), f'{a} {win.violations} {bot.result}')
finally:
    forge.CHALLENGE_RETRY = saved_retry

# 10c') Challenge chỉ sau khi đã mua hết nâng cấp (Đại ca chọn 13/12), lần đầu cũng như sau khi thua: 4/4 mà nút
# Upgrade còn mũi tên thì mua trước; lần mở bảng gần nhất không mua được gì (đang chờ UPGRADE_COOLDOWN) hoặc hết mũi tên
# thì bấm Challenge; tắt việc nâng cấp thì bấm Challenge như cũ
bot = ForgeBot(FakeWindow(dots=4), Settings(), on_log=lambda m, _l: None, vision=VISION)
frame = c.main_frame(badge=True, dots=4)
check('4/4 + Upgrade arrow (first try): buy upgrades first', bot.next_job(frame) == bot.open_upgrade,
      str(bot.next_job(frame)))
bot._cool['upgrade'] = time.time() + 60
check('4/4 + nothing buyable (upgrade cooling): Challenge', bot.next_job(frame) == bot.challenge,
      str(bot.next_job(frame)))
check('4/4 + no Upgrade arrow: Challenge',
      ForgeBot.next_job(bot, c.main_frame(badge=False, dots=4)) == bot.challenge)
bot = ForgeBot(FakeWindow(dots=4), Settings(upgrade=False), on_log=lambda m, _l: None, vision=VISION)
check('4/4 + Upgrade arrow, upgrades off: Challenge', bot.next_job(frame) == bot.challenge, str(bot.next_job(frame)))
# chạy cả vòng: 4/4 + nút sáng + 2 thẻ còn mua được -> mua hết (mũi tên tắt) rồi mới mở Challenge
win = FakeWindow(dots=4, lit=True, cards=[(1, 1), (2, 1)])
bot, logs = run(win, until=lambda w, b: b.challenges == 1 and w.state == 'main', timeout=25)
a = acts(win)
check('4/4 + Upgrade arrow: all upgrades bought before the Challenge',
      'challenge_label' in a and a[0] == 'upgrade_btn' and bot.upgrades == 2 and bot.challenges == 1
      and 'upgrade_btn' not in a[a.index('challenge_label'):] and not win.badge and clean(win),
      f'{a} upgrades={bot.upgrades} {win.violations} {bot.result}')
# Artena mệt khi FEVER đủ: làm việc khác trước (Mission / nâng cấp), không có gì thì mới chờ Artena hồi
bot2 = ForgeBot(FakeWindow(dots=3), Settings(), on_log=lambda m, _l: None, vision=VISION)
check('FEVER ready but tired: upgrade first', bot2.next_job(c.main_frame(fever='100', tired=True, badge=True))
      == bot2.open_upgrade)
check('FEVER ready but tired, nothing else: wait for Artena', bot2.next_job(c.main_frame(fever='100', tired=True,
      badge=False)) == bot2.wait_rested)

# 10d) Màn đang đánh kéo dài quá CHALLENGE_RUN_MAX: dừng báo lỗi, không bấm gì trên màn đánh (kể cả khi màn đánh hiện
# kho đầy, FEVER 100% và thẻ Mission sáng)
saved_run = forge.CHALLENGE_RUN_MAX
forge.CHALLENGE_RUN_MAX = 1.5
try:
    win = FakeWindow(dots=4, lit=True, run_for=60, tempt_on_run=True)
    t0 = time.time()
    bot, logs = run(win, timeout=12, upgrade=False)
    check('challenge screen longer than CHALLENGE_RUN_MAX -> stop, no tap',
          acts(win) == ['challenge_label', 'challenge_btn'] and bot.outcome == 'failed'
          and t('err_challenge_stuck', secs='1.5') in bot.result and time.time() - t0 < 8 and clean(win),
          f'{acts(win)} {bot.result} {time.time() - t0:.1f}s')
finally:
    forge.CHALLENGE_RUN_MAX = saved_run

# 10e) Bắt đầu khi đang đánh Challenge / popup kết quả đang mở: chờ, rồi Back / Confirm đúng 1 lần
for result, tap in (('failed', 'back'), ('success', 'confirm')):
    win = FakeWindow(state='run', dots=4, run_for=1.0)
    win.after_result = result
    win.until['run'] = time.time() + 1.0
    bot, logs = run(win, until=lambda w, b: tap in acts(w) and w.state == 'main', timeout=10, upgrade=False,
                    challenge=False)
    check(f'start during a Challenge ({result}) -> wait, {tap} once', acts(win)[:1] == [tap]
          and acts(win).count(tap) == 1 and not during_run(win) and clean(win), f'{acts(win)} {bot.result}')

# 10f) Popup kết quả: game bỏ qua cú bấm Back (chạy thật 13/12, điện thoại): popup y nguyên thì bấm lại, cách nhau ít
# nhất RESULT_RETRY_WAIT; bỏ qua 2 lần -> cú thứ 3 được, không lỗi; luôn bỏ qua -> MAX_TAP_TRIES cú rồi dừng
win = FakeWindow(state='challenge_failed', dots=4, drop_result_taps=2)
bot, logs = run(win, until=lambda w, b: w.state == 'main' and acts(w), timeout=15, upgrade=False, challenge=False)
gaps = [b - a for a, b in zip(win.times, win.times[1:])]
check('result popup: Back ignored twice -> 3 taps, no error, loss counted once',
      acts(win) == ['back'] * 3 and bot.challenge_fails == 1 and bot.outcome == 'stopped' and clean(win)
      and all(g >= forge.RESULT_RETRY_WAIT for g in gaps)
      and traced(bot, f'Back tap ignored, tapping again (try 3/{forge.MAX_TAP_TRIES})'), f'{acts(win)} {gaps} {bot.result}')
for result, tap, what in (('failed', 'back', 'Back'), ('success', 'confirm', 'Confirm')):
    win = FakeWindow(state=f'challenge_{result}', dots=4, drop_result_taps=99)
    bot, logs = run(win, timeout=20, upgrade=False, challenge=False)
    check(f'result popup: {what} always ignored -> {forge.MAX_TAP_TRIES} taps, then stop with n={forge.MAX_TAP_TRIES}',
          acts(win) == [tap] * forge.MAX_TAP_TRIES and bot.outcome == 'failed' and bot.challenges == 0
          and bot.challenge_fails == 0 and t('err_no_effect', what=what, n=forge.MAX_TAP_TRIES) in bot.result
          and clean(win), f'{acts(win)} {bot.result}')
# giữa hai lần bấm, popup kết quả đổi sang popup khác (Forge Level Up): không bấm Back lại, vòng chính đóng popup đó
win = FakeWindow(state='challenge_failed', dots=4, drop_result_taps=1,
                 on_result_drop=lambda w: setattr(w, 'state', 'levelup'))
bot, logs = run(win, until=lambda w, b: w.state == 'main' and acts(w), timeout=15, upgrade=False, challenge=False)
check('result popup: screen changed between tries -> no second Back, close the new popup, no error',
      acts(win) == ['back', 'tap_close'] and bot.outcome == 'stopped' and clean(win)
      and not traced(bot, 'Back tap ignored'), f'{acts(win)} {bot.result}')
# popup kết quả còn đang hiện dần (hàng nút sáng dần 0.8 s): chỉ bấm khi popup đã đứng yên (bản cũ bấm sau 0.05 s)
win = FakeWindow(state='challenge_failed', dots=4, result_fade=0.8)
bot, logs = run(win, until=lambda w, b: w.state == 'main' and acts(w), timeout=15, upgrade=False, challenge=False)
check('result popup: first Back only after the popup settled (fade-in), one tap',
      acts(win) == ['back'] and clean(win) and win.times and win.times[0] - win.result_at >= 0.8
      and bot.outcome == 'stopped', f'{acts(win)} {win.violations} {bot.result}')

# 10g) Ngay trước cú bấm nút Challenge, Challenge đã bắt đầu (màn mở đầu: cái đe): không bấm gì, không lỗi "màn hình đã
# đổi", chờ kết quả như sau một cú bấm Challenge rồi Confirm
win = FakeWindow(dots=4, lit=True, intro_before_press=True, countdown=0.4, run_for=0.8)
bot, logs = run(win, until=lambda w, b: b.challenges == 1 and w.state == 'main', timeout=15, upgrade=False)
check('challenge: intro already showing before the button tap -> no Challenge tap, waits, Confirm',
      acts(win) == ['challenge_label', 'confirm', 'tap_close'] and bot.challenges == 1 and not during_run(win)
      and bot.outcome == 'stopped' and clean(win) and logged(logs, t('log_challenge_started')),
      f'{acts(win)} {win.violations} {bot.result}')
check('vision: synthetic Challenge intro frame -> challenge_intro', VISION.screen(
    (lambda w: (setattr(w, 'state', 'intro'), w.capture())[1])(FakeWindow())) == 'challenge_intro')
WINDOWS.pop()

# 10h) Như log chạy thật 13/12: bấm Challenge xong, màn Rèn còn hiện 0.6 s và vòng FEVER đủ 100%: không bấm FEVER (hay
# việc nào khác) tới khi Challenge xong; sau đó mới bấm FEVER
win = FakeWindow(dots=4, lit=True, linger=0.6, fever_on_press=True, countdown=0.4, run_for=0.8)
bot, logs = run(win, until=lambda w, b: b.challenges == 1 and b.fevers == 1 and w.state == 'main', timeout=20,
                upgrade=False)
a = acts(win)
check('challenge: main screen right after the Challenge press -> no FEVER until the result, FEVER after',
      a[:3] == ['challenge_label', 'challenge_btn', 'confirm'] and 'fever' in a and a.index('fever') > a.index('confirm')
      and bot.challenges == 1 and bot.fevers == 1 and clean(win) and not during_run(win)
      and traced(bot, 'main right after the Challenge press: waiting for the Challenge, tapping nothing'),
      f'{a} {win.violations} {bot.result}')

# 10i) Ảnh ngay trước cú bấm đầu sai phép kiểm (ở đây: ô kho, kho đầy): nhìn thêm tối đa LOOK_AGAIN giây trước khi báo
# "màn hình đã đổi". Đúng lại -> bấm; popup đã biết thay chỗ -> không bấm, vòng chính đóng popup; màn lạ ở lại -> dừng
class LookWindow(FakeWindow):
    """Ngay trước cú bấm ô kho đầu tiên (lúc bot xem con trỏ chuột, màn Rèn, kho đầy), màn chuyển sang `state`; sau
    `back` giây (None: không bao giờ) quay về màn Rèn."""
    def __init__(self, state, back, **kw):
        super().__init__(full=True, **kw)
        self.to, self.back, self.done = state, back, False

    def cursor_on_game(self):
        if not self.done and self.state == 'main' and self.full:
            self.done, self.state = True, self.to
            if self.back is not None:
                threading.Timer(self.back, lambda: setattr(self, 'state', 'main')).start()
        return super().cursor_on_game()


win = LookWindow('unknown', 0.25)
bot, logs = run(win, until=lambda w, b: b.sold == 1 and w.state == 'main', timeout=10, **ONLY_SELL)
check('look again: unknown popup for 0.25 s right before the first tap -> taps once it is back, sells, no error',
      acts(win) == ['storage', 'sell_all'] and bot.sold == 1 and bot.outcome == 'stopped' and clean(win)
      and traced(bot, 'screen right again after a look, clicking'), f'{acts(win)} {bot.result}')
win = LookWindow('levelup', None)
bot, logs = run(win, until=lambda w, b: b.sold == 1 and w.state == 'main', timeout=10, **ONLY_SELL)
check('look again: known popup replaces the forge right before the first tap -> no tap, close it, then sell',
      acts(win) == ['tap_close', 'storage', 'sell_all'] and bot.sold == 1 and bot.outcome == 'stopped' and clean(win),
      f'{acts(win)} {bot.result}')
win = LookWindow('unknown', None)
t0 = time.time()
bot, logs = run(win, timeout=10, **ONLY_SELL)
check('look again: unknown popup stays past LOOK_AGAIN -> no tap, stop (screen changed)',
      acts(win) == [] and bot.outcome == 'failed' and t('err_screen_changed', what=t('what_storage')) in bot.result
      and time.time() - t0 >= forge.LOOK_AGAIN, f'{acts(win)} {bot.result}')

# 11) Challenge 4/4 nhưng nút xám / lưng chừng: không bấm, đóng popup, không mở lại ngay (cooldown)
for lit in (False, 'mid'):
    win = FakeWindow(dots=4, lit=lit)
    bot, logs = run(win, timeout=2.0, upgrade=False)
    check(f'challenge {lit}: never pressed, popup opened once',
          acts(win) == ['challenge_label', 'tap_close'] and bot.challenges == 0 and clean(win)
          and any(t('log_challenge_not_lit', mins=f'{forge.CHALLENGE_COOLDOWN / 60:g}') in m for m in logs),
          f'{acts(win)} {bot.result}')

# 12) Chỉ 3/4: không mở popup
win = FakeWindow(dots=3, lit=True)
bot, logs = run(win, timeout=1.2, upgrade=False)
check('challenge 3/4: nothing', acts(win) == [], str(acts(win)))

# 13) Popup lạ (có / không có Tap to close): dừng, không bấm gì
for state in ('unknown', 'unknown_tc'):
    win = FakeWindow(state='main', full=True)
    win.state = state
    t0 = time.time()
    bot, logs = run(win, timeout=10)
    check(f'{state} popup at start -> not forge, no click', acts(win) == [] and bot.outcome == 'failed'
          and t('err_not_forge') in bot.result, bot.result)
win = FakeWindow()
threading.Timer(0.6, lambda: setattr(win, 'state', 'unknown_tc')).start()
t0 = time.time()
bot, logs = run(win, timeout=10)
check('unknown popup while running -> stop without clicking', acts(win) == [] and bot.outcome == 'failed'
      and t('err_unknown_popup') in bot.result and time.time() - t0 < 6, f'{bot.result} {time.time() - t0:.1f}s')
folder = os.path.join(forge.DIAG, f'run_{bot.run_id}')
jpgs = [f for f in os.listdir(folder) if f.endswith('.jpg')] if os.path.isdir(folder) else []
check('error -> recent screenshots saved', len(jpgs) >= 2 and any(folder in m for m in logs), f'{len(jpgs)} images')

# 14) Mất kết nối: dừng ngay, không chạm dải
win = FakeWindow()
threading.Timer(0.6, lambda: setattr(win, 'state', 'connection')).start()
bot, logs = run(win, timeout=10)
check('connection error -> stop at once, no tap', acts(win) == [] and t('err_connection') in bot.result, bot.result)

# 15) Popup đã biết đang mở lúc bắt đầu (Crafting Info / Forge Level Up / Request): đóng bằng Tap to close
for state in ('crafting', 'levelup', 'request'):
    win = FakeWindow(state=state)
    bot, logs = run(win, until=lambda w, b: w.state == 'main', timeout=5)
    check(f'{state} popup -> Tap to close', acts(win) == ['tap_close'] and clean(win), f'{acts(win)} {bot.result}')

# 15b) Bấm Bắt đầu ở bất kỳ màn nào của sự kiện: bot xử lý như lúc đang chạy, không bấm gì mới
# Bảng Upgrade đang mở, việc nâng cấp bật: mua thẻ có mũi tên rồi đóng bảng (chạm chỗ trống phía trên bảng)
win = FakeWindow(state='upgrade', cards=[(1, 1), (2, 0)])
bot, logs = run(win, until=lambda w, b: w.state == 'main', timeout=10, challenge=False)
check('start on the Upgrade panel (upgrades on) -> buy, then close the panel',
      acts(win) == ['buy 1', 'close_upgrade'] and bot.upgrades == 1 and clean(win) and bot.outcome == 'stopped'
      and t('err_not_forge') not in (bot.result or ''), f'{acts(win)} {win.violations} {bot.result}')
# Bảng Upgrade đang mở, việc nâng cấp tắt: chỉ đóng bảng, không mua
win = FakeWindow(state='upgrade', cards=[(1, 1)])
bot, logs = run(win, until=lambda w, b: w.state == 'main', timeout=10, upgrade=False, challenge=False)
check('start on the Upgrade panel (upgrades off) -> close it, no buy',
      acts(win) == ['close_upgrade'] and bot.upgrades == 0 and clean(win) and bot.outcome == 'stopped',
      f'{acts(win)} {win.violations} {bot.result}')
# Bảng Upgrade đang mở và bấm Dừng ngay: đóng bảng rồi mới dừng, không mua
win = FakeWindow(state='upgrade', cards=[(1, 1)])
logs = []
bot = ForgeBot(win, Settings(check_every=0.3), on_log=lambda m, _l: logs.append(m), vision=VISION)
bot.stop()
bot.start()
bot.thread.join(10)
check('start on the Upgrade panel + Stop -> close the panel, no buy, stopped',
      acts(win) == ['close_upgrade'] and bot.upgrades == 0 and bot.outcome == 'stopped' and clean(win),
      f'{acts(win)} {bot.result}')
# Popup kho / Promotion Rewards (nút xám) đang mở lúc bắt đầu: đóng bằng Tap to close
for state in ('storage', 'challenge'):
    win = FakeWindow(state=state)
    bot, logs = run(win, until=lambda w, b: w.state == 'main', timeout=5, upgrade=False, challenge=False)
    check(f'start on the {state} popup -> Tap to close', acts(win) == ['tap_close'] and win.sells == 0
          and clean(win), f'{acts(win)} {bot.result}')
# Popup kết quả Challenge đang mở lúc bắt đầu: thắng -> Confirm 1 lần (rồi đóng popup bậc kế tiếp); thua -> Back 1 lần
for result, want in (('success', ['confirm', 'tap_close']), ('failed', ['back'])):
    win = FakeWindow(state=f'challenge_{result}', dots=4)
    bot, logs = run(win, until=lambda w, b: w.state == 'main' and acts(w), timeout=10, upgrade=False,
                    challenge=False)
    check(f'start on the Challenge {result} popup -> {" + ".join(want)} once', acts(win) == want
          and not during_run(win) and clean(win) and bot.outcome == 'stopped', f'{acts(win)} {bot.result}')
# Đang đánh Challenge lúc bắt đầu mà màn đánh không hết: không bấm gì, quá CHALLENGE_RUN_MAX thì dừng báo lỗi
saved_run = forge.CHALLENGE_RUN_MAX
forge.CHALLENGE_RUN_MAX = 1.5
try:
    win = FakeWindow(state='run', dots=4, full=True, fever='100')     # kho đầy, FEVER 100%: vẫn không bấm
    win.until['run'] = time.time() + 60
    bot, logs = run(win, timeout=12, upgrade=False)
    check('start during a Challenge that never ends -> no tap, stop after CHALLENGE_RUN_MAX',
          acts(win) == [] and not win.taps and bot.outcome == 'failed'
          and t('err_challenge_stuck', secs='1.5') in bot.result, f'{win.taps} {bot.result}')
finally:
    forge.CHALLENGE_RUN_MAX = saved_run
# Màn lạ / bị che lúc bắt đầu: vẫn dừng như cũ, không bấm gì
for state in ('countdown', 'covered_storage'):
    win = FakeWindow(state=state)
    bot, logs = run(win, timeout=10)
    check(f'start on an unknown screen ({state}) -> not forge, no tap', not win.taps and bot.outcome == 'failed'
          and t('err_not_forge') in bot.result, f'{win.taps} {bot.result}')

# 16) Công tắc tắt: kho đầy, FEVER 100%, 4/4 sáng, có thẻ mua -> không bấm gì
win = FakeWindow(full=True, fever='100', dots=4, lit=True, cards=[(1, 2)])
win.request = True
bot, logs = run(win, timeout=1.5, sell=False, upgrade=False, challenge=False, fever=False, missions=False,
                claim_requests=False)
check('every task off -> no click (Request dot too)', acts(win) == [] and not win.taps and bot.outcome == 'stopped',
      str(win.taps))

# 17) Mission / Request bật (mặc định): thẻ Mission không sáng viền, nút Request không có chấm -> không bấm
win = FakeWindow(missions=(30,))
bot, logs = run(win, timeout=1.5)
check('mission not glowing / no Request dot: no click', acts(win) == [] and Settings().missions
      and Settings().claim_requests, str(acts(win)))

# 17b) Thẻ Mission sáng viền: bấm thẻ đúng 1 lần, thẻ đổi -> đếm; nhiệm vụ kế tiếp xong sau 1 s -> nhận ở lượt sau
win = FakeWindow(missions=(0, 1.0, 60))
bot, logs = run(win, until=lambda w, b: b.missions == 2, timeout=12)
check('mission glowing: one tap per claim, chained mission claimed later',
      acts(win) == ['mission', 'mission'] and bot.missions == 2 and win.mission_idx == 2
      and win.times[1] - win.times[0] >= 1.0 and clean(win)
      and any(t('log_mission', n=2) in m for m in logs), f'{acts(win)} {win.violations} {bot.result}')

# 17c) Mission tắt: thẻ sáng cũng không bấm
win = FakeWindow(missions=(0,))
bot, logs = run(win, timeout=1.2, missions=False)
check('mission off: glowing card not tapped', acts(win) == [], str(acts(win)))

# 17d) Bấm thẻ Mission mà không có tác dụng: thẻ y nguyên, vẫn sáng thì bấm lại; cú thứ MAX_TAP_TRIES vẫn không đổi
# thì dừng báo lỗi
win = FakeWindow(missions=(0,), ignore_mission=True)
bot, logs = run(win, timeout=15)
check(f'mission tap with no effect -> {forge.MAX_TAP_TRIES} taps, then stop',
      acts(win) == ['mission'] * forge.MAX_TAP_TRIES and bot.outcome == 'failed'
      and t('err_no_effect', what=t('what_mission'), n=forge.MAX_TAP_TRIES) in bot.result and bot.missions == 0,
      f'{acts(win)} {bot.result}')
win = FakeWindow(missions=(0, 60), drop_mission_taps=2)
bot, logs = run(win, until=lambda w, b: b.missions == 1, timeout=15)
check('mission tap ignored twice -> 3 taps, claimed once, no error', acts(win) == ['mission'] * 3 and bot.missions == 1
      and bot.outcome == 'stopped' and clean(win), f'{acts(win)} {bot.result}')


class GlowOffWindow(FakeWindow):
    """Game bỏ qua cú bấm thẻ Mission đầu, rồi viền sáng tắt 1 s (nhấp nháy) đúng lúc bot kiểm trước cú bấm lại."""
    def _click(self, bx, by):
        n = self.drop_mission_taps
        super()._click(bx, by)
        if self.drop_mission_taps < n:
            self.mission_at = time.time() + 1.0


win = GlowOffWindow(missions=(0, 60), drop_mission_taps=1)
bot, logs = run(win, until=lambda w, b: b.missions == 1, timeout=15)
check('mission: glow off on the check before tapping again -> no tap, no error, claimed when it glows again',
      acts(win) == ['mission', 'mission'] and bot.missions == 1 and bot.outcome == 'stopped' and clean(win)
      and t('err_no_effect', what=t('what_mission'), n=1) not in (bot.result or ''), f'{acts(win)} {bot.result}')

# 17r) Request: nút có chấm cam -> mở popup (cú bấm duy nhất vào vùng nút Request) -> bấm 1 lần thẻ đã xong trái nhất
# (hình món đồ) -> hết chấm -> đếm, đóng popup bằng Tap to close; nút hết chấm thì không mở lại
PC_DOTS = (160, 318, 477, 635, 793)
win = FakeWindow(request=True, request_dots=PC_DOTS)
bot, logs = run(win, until=lambda w, b: b.requests == 1 and w.state == 'main', timeout=10)
card_tap = next((p for (_, p), (_, w) in zip(win.raw, win.clicks) if w == 'request_card'), None)
in_request_zone = [p for _, p in win.taps if 9 <= p[0] < 90 and 382 <= p[1] < 460]
check('request: open, tap the leftmost finished card once, wait, close, count 1',
      acts(win) == ['request_btn', 'request_card', 'tap_close'] and bot.requests == 1 and clean(win)
      and card_tap == (PC_DOTS[0] + forge.REQUEST_CARD_DX, forge.REQUEST_CARD_Y) and len(in_request_zone) == 1
      and logged(logs, t('log_request', n=1)) and bot.outcome == 'stopped', f'{acts(win)} {card_tap} {bot.result}')
win = FakeWindow(request=True, request_dots=PC_DOTS)
bot, logs = run(win, timeout=2.5)
check('request: claimed, button dot gone -> not opened again', acts(win) == ['request_btn', 'request_card', 'tap_close']
      and bot.requests == 1 and clean(win), f'{acts(win)} {bot.result}')

# danh sách đã kéo ngang (chấm trái nhất ở x 129) + vị trí / nhịp click ngẫu nhiên: mọi cú bấm ngoài vùng cấm
win = FakeWindow(request=True, request_dots=(129, 288, 446, 604))
bot, logs = run(win, until=lambda w, b: b.requests == 1 and w.state == 'main', timeout=10, tap_offset=True,
                tap_delay=True)
check('request: scrolled list + random tap position -> leftmost card, no forbidden tap',
      acts(win) == ['request_btn', 'request_card', 'tap_close'] and bot.requests == 1 and clean(win)
      and bot.outcome == 'stopped', f'{acts(win)} {win.violations} {bot.result}')

# Nhận xong mà thẻ trái nhất "Complete" (mọi thẻ trong ngày đã nhận) -> nhớ "<máy chủ>|<ngày>" (settings.json), không mở
# lại tới giờ reset của máy chủ (đồng hồ giả: forge.utc_now), kể cả khi nút vẫn còn chấm (như ảnh điện thoại) hay mở lại
# tool
REAL_UTC_NOW = forge.utc_now
CLOCK = [datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)]       # Global: ngày 12/12, reset kế tiếp 13/12 10:00 UTC
forge.utc_now = lambda: CLOCK[0]
DAY_GLOBAL, RESET_GLOBAL = forge.game_day('Global', CLOCK[0])
DONE_TODAY = t('log_request_done_today', time=RESET_GLOBAL)


def saved():
    with open(c.SETTINGS, encoding='utf-8') as f:
        return json.load(f)


win = FakeWindow(request=True, request_dots=PC_DOTS, request_stays=True, complete_after=(True,))
bot, logs = run(win, timeout=4.0)
check('request day: claim, leftmost card then "Complete" -> day stored + saved, "done for today" logged once, '
      'not reopened the same day although the button keeps its dot',
      acts(win) == ['request_btn', 'request_card', 'tap_close'] and bot.requests == 1
      and bot.cfg.request_day == DAY_GLOBAL == 'Global|2026-12-12' and saved().get('request_day') == DAY_GLOBAL
      and len([m for m in logs if DONE_TODAY in m]) == 1 and not logged(logs, t('log_request_none'))
      and clean(win), f'{acts(win)} {bot.cfg.request_day} {logs}')
# mở lại tool cùng ngày (bot mới, settings.json đã lưu): nút vẫn có chấm, thẻ vẫn có chấm -> không mở popup
win = FakeWindow(request=True, request_dots=PC_DOTS)
logs = []
cfg = Settings.load()
cfg.check_every = 0.3
bot = ForgeBot(win, cfg, on_log=lambda m, _l: logs.append(m), vision=VISION)
bot.start()
time.sleep(2.0)
bot.stop()
bot.thread.join(15)
check('request day: restart the same day (settings loaded) -> no tap, "done for today" logged once',
      cfg.request_day == DAY_GLOBAL and not win.taps and bot.requests == 0
      and len([m for m in logs if DONE_TODAY in m]) == 1, f'{win.taps} {logs}')
# cuối ngày (1 giây trước reset): vẫn không mở; sau giờ reset kế tiếp: mở lại, nhận, ghi ngày mới
CLOCK[0] = datetime(2026, 12, 13, 9, 59, 59, tzinfo=timezone.utc)
win = FakeWindow(request=True, request_dots=PC_DOTS)
bot, logs = run(win, timeout=1.5, request_day=DAY_GLOBAL)
check('request day: 1 s before the Global reset (10:00 UTC) -> still not opened, skipped by the day guard',
      not win.taps and len([m for m in logs if t('log_request_done_today',
                                                  time=forge.game_day('Global', CLOCK[0])[1]) in m]) == 1
      and forge.game_day('Global', CLOCK[0])[1]
      == datetime(2026, 12, 13, 10, 0, tzinfo=timezone.utc).astimezone().strftime('%H:%M'), f'{win.taps} {logs}')
CLOCK[0] = datetime(2026, 12, 13, 10, 0, 1, tzinfo=timezone.utc)
win = FakeWindow(request=True, request_dots=PC_DOTS, complete_after=(True,))
bot, logs = run(win, until=lambda w, b: b.requests == 1 and w.state == 'main', timeout=10, request_day=DAY_GLOBAL)
check('request day: after the next reset -> opened and claimed again, new day stored',
      acts(win) == ['request_btn', 'request_card', 'tap_close'] and bot.requests == 1
      and bot.cfg.request_day == 'Global|2026-12-13' and saved().get('request_day') == 'Global|2026-12-13',
      f'{acts(win)} {bot.cfg.request_day} {saved().get("request_day")}')
# đổi máy chủ (cùng lúc, đã nhận ở Global): ngày của máy chủ khác chưa nhận -> mở lại
CLOCK[0] = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
win = FakeWindow(request=True, request_dots=PC_DOTS, complete_after=(True,))
bot, logs = run(win, until=lambda w, b: b.requests == 1 and w.state == 'main', timeout=10, request_day=DAY_GLOBAL,
                server='Europe')
check('request day: server changed (Global -> Europe) -> opened again, Europe day stored',
      acts(win) == ['request_btn', 'request_card', 'tap_close'] and bot.cfg.request_day == 'Europe|2026-12-12',
      f'{acts(win)} {bot.cfg.request_day}')
# máy chủ lạ: tính như Global (không dừng vì lỗi), lưu ngày Global; settings.json ghi máy chủ lạ -> Global
win = FakeWindow(request=True, request_dots=PC_DOTS, complete_after=(True,))
bot, logs = run(win, until=lambda w, b: b.requests == 1 and w.state == 'main', timeout=10, server='Mars')
check('request day: unknown server -> counted as Global', bot.requests == 1 and bot.cfg.request_day == DAY_GLOBAL
      and bot.outcome == 'stopped', f'{bot.cfg.request_day} {bot.result}')
loaded = []
for raw in ('Mars', 5, None, [], {}, 'global'):        # settings.json sửa tay
    with open(c.SETTINGS, 'w', encoding='utf-8') as f:
        json.dump({'server': raw, 'request_day': 5}, f)
    cfg = Settings.load()
    loaded.append((cfg.server, cfg.request_day))
check('settings: unknown / non-text server -> Global, bad request_day -> empty',
      loaded == [('Global', '')] * 6 and forge.game_day([])[0].startswith('Global|'), str(loaded))
check('settings: default server Global, no request day', Settings().server == 'Global' and Settings().request_day == '')
# giờ reset hằng ngày (checklist.SERVERS): Asia -6 (18:00 UTC hôm trước), Europe 3 (03:00 UTC), Global 10 (10:00 UTC)
BOUNDS = (('Asia', (2026, 12, 12, 17, 59, 59), '2026-12-12'), ('Asia', (2026, 12, 12, 18, 0, 0), '2026-12-13'),
          ('Korea', (2026, 12, 12, 18, 0, 0), '2026-12-13'), ('Europe', (2026, 12, 12, 2, 59, 59), '2026-12-11'),
          ('Europe', (2026, 12, 12, 3, 0, 0), '2026-12-12'), ('Global', (2026, 12, 12, 9, 59, 59), '2026-12-11'),
          ('Global', (2026, 12, 12, 10, 0, 0), '2026-12-12'), ('Foundry', (2026, 12, 12, 10, 0, 0), '2026-12-12'))
bad = [(srv, at, forge.game_day(srv, datetime(*at, tzinfo=timezone.utc))[0]) for srv, at, day in BOUNDS
       if forge.game_day(srv, datetime(*at, tzinfo=timezone.utc))[0] != f'{srv}|{day}']
reset = forge.game_day('Asia', datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc))[1]
check('game day boundaries: Asia 18:00 UTC, Europe 03:00 UTC, Global / Foundry 10:00 UTC', not bad, str(bad))
check('next reset shown in local time HH:MM',
      reset == datetime(2026, 12, 12, 18, 0, tzinfo=timezone.utc).astimezone().strftime('%H:%M'), reset)


class ResetWindow(FakeWindow):
    """Popup Request: giờ reset của máy chủ trôi qua ngay khi popup vừa mở (đồng hồ giả nhảy qua 10:00 UTC)."""
    def capture(self):
        if self.state == 'request' and CLOCK[0] < datetime(2026, 12, 13, 10, 0, tzinfo=timezone.utc):
            CLOCK[0] = datetime(2026, 12, 13, 10, 0, 1, tzinfo=timezone.utc)
        return super().capture()


# mở popup lúc 09:59:59 (ngày 12/12), đọc dấu "Complete" xong thì đã sang ngày 13/12: dấu là của hôm qua -> không nhớ ngày,
# chờ REQUEST_COOLDOWN (nút vẫn có chấm: không mở lại ngay rồi lấy dấu cũ làm dấu của ngày mới)
CLOCK[0] = datetime(2026, 12, 13, 9, 59, 59, tzinfo=timezone.utc)
win = ResetWindow(request=True, request_complete=True)
bot, logs = run(win, timeout=4.0)
check('request day: daily reset while the popup is open -> no day stored (the "Complete" stamps were yesterday\'s), '
      'button dot still on -> cooldown, opened once only',
      acts(win) == ['request_btn', 'tap_close'] and CLOCK[0].day == 13 and bot.cfg.request_day == ''
      and bot.cooling('request') and not logged(logs, t('log_request_none')), f'{acts(win)} {bot.cfg.request_day} {logs}')
forge.utc_now = REAL_UTC_NOW


def fresh_settings():
    """Xoá settings.json trước một lượt chạy (để biết lượt đó có ghi request_day hay không)."""
    if os.path.exists(c.SETTINGS):
        os.remove(c.SETTINGS)


def no_day_mark(bot):
    """Không nhận được: không nhớ ngày (cả trong bot lẫn settings.json), chỉ chờ REQUEST_COOLDOWN."""
    return bot.cfg.request_day == '' and (not os.path.exists(c.SETTINGS) or saved().get('request_day', '') == '')


# không có gì để nhận: đóng popup, không bấm thẻ nào, 300 s sau mới mở lại (chấm vẫn còn)
fresh_settings()
win = FakeWindow(request=True)
bot, logs = run(win, timeout=2.5)
cool_left = bot._cool.get('request', 0) - time.time()
check('request: nothing to claim -> close, no card tap, not reopened within the cooldown',
      acts(win) == ['request_btn', 'tap_close'] and bot.requests == 0 and logged(logs, t('log_request_none'))
      and cool_left > forge.REQUEST_COOLDOWN - 10 and bot.outcome == 'stopped' and clean(win) and no_day_mark(bot),
      f'{acts(win)} cool {cool_left:.0f}s {bot.result} {bot.cfg.request_day}')

# thẻ trái nhất "Complete": chỉ khi đó mới nhớ ngày. Còn thẻ chưa xong sau khi nhận -> không nhớ ngày, chờ REQUEST_COOLDOWN
# (nút vẫn có chấm như ảnh điện thoại: không mở lại trong lúc chờ), nút có chấm lại sau đó -> mở và nhận tiếp
DONE_NOW = t('log_request_done_today', time=forge.game_day('Global')[1])
fresh_settings()
win = FakeWindow(request=True, request_dots=PC_DOTS, request_stays=True)
bot, logs = run(win, timeout=4.0)
check('request: claimed, leftmost card not "Complete" -> no day mark, cooldown, not reopened within it',
      acts(win) == ['request_btn', 'request_card', 'tap_close'] and bot.requests == 1 and bot.cooling('request')
      and no_day_mark(bot) and not logged(logs, DONE_NOW) and bot.outcome == 'stopped' and clean(win),
      f'{acts(win)} {bot.cfg.request_day} {logs}')
saved_cooldown = forge.REQUEST_COOLDOWN
forge.REQUEST_COOLDOWN = 1.0
fresh_settings()
win = FakeWindow(request=True, request_dots=PC_DOTS, request_again=(3.0, (318, 477)), complete_after=(False, True))
bot, logs = run(win, until=lambda w, b: b.requests == 2 and w.state == 'main', timeout=15)
day_after_two = bot.cfg.request_day
check('request: dot back later the same day -> opened and claimed again; day stored only once the leftmost card is '
      '"Complete"', acts(win) == ['request_btn', 'request_card', 'tap_close'] * 2 and bot.requests == 2
      and day_after_two == forge.game_day('Global')[0] and logged(logs, DONE_NOW) and clean(win),
      f'{acts(win)} {day_after_two} {logs}')
forge.REQUEST_COOLDOWN = saved_cooldown
# mở popup mà không có gì để nhận, thẻ trái nhất "Complete" (đã nhận bằng tay): nhớ ngày, không ghi "5 phút nữa xem lại"
fresh_settings()
win = FakeWindow(request=True, request_complete=True)
bot, logs = run(win, timeout=3.0)
check('request: nothing to claim and leftmost card "Complete" -> close, day stored, "done for today" once, no card tap',
      acts(win) == ['request_btn', 'tap_close'] and bot.requests == 0
      and bot.cfg.request_day == saved().get('request_day') == forge.game_day('Global')[0]
      and not logged(logs, t('log_request_none'))
      and len([m for m in logs if DONE_NOW in m]) == 1 and clean(win), f'{acts(win)} {bot.cfg.request_day} {logs}')
# không chắc (dấu "Complete" lúc có lúc không, như khi danh sách đang trượt): không nhớ ngày
fresh_settings()
win = FakeWindow(request=True, request_dots=PC_DOTS, complete_after=('flicker',))
bot, logs = run(win, timeout=6.0)
check('request: "Complete" read not steady after the claim -> no day mark, cooldown',
      acts(win) == ['request_btn', 'request_card', 'tap_close'] and bot.requests == 1 and bot.cooling('request')
      and no_day_mark(bot) and clean(win), f'{acts(win)} {bot.cfg.request_day} {logs}')
fresh_settings()
win = FakeWindow(request=True, request_complete='flicker')
bot, logs = run(win, timeout=6.0)
check('request: nothing to claim, "Complete" read not steady -> no day mark, "nothing to claim" + cooldown',
      acts(win) == ['request_btn', 'tap_close'] and logged(logs, t('log_request_none')) and bot.cooling('request')
      and no_day_mark(bot) and clean(win), f'{acts(win)} {bot.cfg.request_day} {logs}')
# thẻ vừa nhận hiện "Complete" tại chỗ (thẻ 1) trước khi dời về cuối, thẻ 2 chưa xong: không nhớ ngày
fresh_settings()
win = FakeWindow(request=True, request_dots=PC_DOTS, complete_after=('first',))
bot, logs = run(win, timeout=6.0)
check('request: after the claim only card 1 shows "Complete" (card 2 not) -> no day mark, cooldown',
      acts(win) == ['request_btn', 'request_card', 'tap_close'] and bot.requests == 1 and bot.cooling('request')
      and no_day_mark(bot) and not logged(logs, DONE_NOW) and clean(win), f'{acts(win)} {bot.cfg.request_day} {logs}')
# chạy thật 13/12 (BlueStacks 1920x1080): ngay sau cú nhận, banner phần thưởng của game nằm đè lên hai tab hơn 3 s (lâu
# hơn UNKNOWN_POPUP_WAIT và REQUEST_TIMEOUT); popup vẫn là Request (nhận ra nhờ dòng chân popup), không bấm gì lúc
# banner còn hiện, tính là đã nhận, đọc "Complete" sau khi banner tan rồi đóng popup như cũ
UNKNOWN_POPUP = t('err_unknown_popup').split(':')[0]
fresh_settings()
win = FakeWindow(request=True, request_dots=PC_DOTS, complete_after=(True,), banner_for=2.5)
bot, logs = run(win, until=lambda w, b: b.requests == 1 and w.state == 'main', timeout=15)
check('request: reward banner over the tabs for 2.5 s after the claim -> no tap while it is up, counted once, day '
      'stored, popup closed, no unknown-popup stop',
      acts(win) == ['request_btn', 'request_card', 'tap_close'] and bot.requests == 1 and not win.banner_taps
      and bot.cfg.request_day == forge.game_day('Global')[0] and win.state == 'main' and bot.outcome == 'stopped'
      and not logged(logs, UNKNOWN_POPUP) and clean(win),
      f'{acts(win)} req={bot.requests} banner_taps={win.banner_taps} {bot.outcome} {bot.result} {win.violations}')
# popup Request đã mở sẵn kèm banner khi bot nhìn lần đầu (game tự mở / tự nhận): không dừng, không bấm tới khi thấy
# tab, rồi đóng popup như cũ
win = FakeWindow(state='request', banner_now=2.5, request_complete=True)
bot, logs = run(win, until=lambda w, b: w.state == 'main', timeout=10)
check('request: popup already open under the reward banner at the start -> waits (no tap), then Tap to close',
      acts(win) == ['tap_close'] and not win.banner_taps and win.state == 'main' and bot.outcome == 'stopped'
      and not logged(logs, UNKNOWN_POPUP) and clean(win),
      f'{acts(win)} banner_taps={win.banner_taps} {bot.outcome} {bot.result}')
# banner không tan sau REQUEST_BANNER_WAIT: dừng như popup lạ, không bấm xuyên banner
saved_wait = getattr(forge, 'REQUEST_BANNER_WAIT', None)
forge.REQUEST_BANNER_WAIT = 1.5
try:
    fresh_settings()
    win = FakeWindow(request=True, request_dots=PC_DOTS, complete_after=(True,), banner_for=30.0)
    bot, logs = run(win, timeout=10)
    check('request: reward banner stays longer than REQUEST_BANNER_WAIT -> stop (unknown popup), no tap through it',
          acts(win) == ['request_btn', 'request_card'] and not win.banner_taps and bot.outcome == 'failed'
          and UNKNOWN_POPUP in (bot.result or '') and clean(win),
          f'{acts(win)} banner_taps={win.banner_taps} {bot.outcome} {bot.result}')
    win = FakeWindow(state='request', banner_now=30.0)
    bot, logs = run(win, timeout=10)
    check('request: popup open at the start under a banner that never leaves -> stop (unknown popup), no tap',
          not win.taps and bot.outcome == 'failed' and UNKNOWN_POPUP in (bot.result or ''),
          f'{acts(win)} {bot.outcome} {bot.result}')
finally:
    if saved_wait is None:
        del forge.REQUEST_BANNER_WAIT
    else:
        forge.REQUEST_BANNER_WAIT = saved_wait


class CoolLog(dict):
    """bot._cool ghi lại thời gian chờ (giây) mỗi lần đặt cho việc 'request'."""
    def __init__(self):
        super().__init__()
        self.waits = []

    def __setitem__(self, job, until):
        if job == 'request':
            self.waits.append(round(until - time.time(), 1))
        super().__setitem__(job, until)


# chấm trên nút không tắt mà mở ra không có gì để nhận (như ảnh điện thoại sau khi nhận): chờ gấp đôi mỗi lần, tối đa
# REQUEST_COOLDOWN_MAX; chấm tắt thì chờ lại từ đầu (lượt chờ rút về REQUEST_COOLDOWN kể từ lần mở trước, không ngắn hơn)
saved_cooldown, saved_max = forge.REQUEST_COOLDOWN, forge.REQUEST_COOLDOWN_MAX
forge.REQUEST_COOLDOWN, forge.REQUEST_COOLDOWN_MAX = 0.5, 1.0
fresh_settings()
win = FakeWindow(request=True)
logs = []
bot = ForgeBot(win, Settings(check_every=0.3), on_log=lambda m, _l: logs.append(m), vision=VISION)
bot._cool = CoolLog()
bot.start()
deadline = time.time() + 20
while len(bot._cool.waits) < 3 and time.time() < deadline:
    time.sleep(0.05)
waits_sticky, opens_sticky = list(bot._cool.waits), acts(win).count('request_btn')
win.request = False                         # chấm trên nút tắt
deadline = time.time() + 5
while bot._request_idle and time.time() < deadline:
    time.sleep(0.05)
idle_after_off, cut = bot._request_idle, bot._cool.waits[3:4]      # lượt chờ 1.0 s rút về <= 0.5 s từ lần mở trước
win.request = True                          # chấm hiện lại: mở khi hết lượt chờ đã rút, lần chờ kế tiếp lại 0.5 s
deadline = time.time() + 10
while len(bot._cool.waits) < 5 and time.time() < deadline:
    time.sleep(0.05)
bot.stop()
bot.thread.join(15)
forge.REQUEST_COOLDOWN, forge.REQUEST_COOLDOWN_MAX = saved_cooldown, saved_max
check('request: button dot stays, nothing to claim each time -> waits 0.5 / 1.0 / 1.0 s (doubling, capped); dot off '
      '-> reset, wait cut to 0.5 s from the last opening (never shorter); dot back -> opened again, wait 0.5 s again',
      waits_sticky[:3] == [0.5, 1.0, 1.0] and opens_sticky == 3 and idle_after_off == 0
      and len(cut) == 1 and cut[0] <= 0.5 and bot._cool.waits[4:5] == [0.5]
      and acts(win).count('tap_close') == acts(win).count('request_btn') >= 4
      and bot.requests == 0 and no_day_mark(bot) and clean(win), f'{bot._cool.waits} {acts(win)} {bot.result}')

# bấm thẻ mà chấm vẫn đúng trên thẻ đó: bấm lại, cú thứ MAX_TAP_TRIES vẫn không nhận được thì dừng báo lỗi, không nhớ ngày
REQUEST_CARDS_MAX = ['request_btn'] + ['request_card'] * forge.MAX_TAP_TRIES
fresh_settings()
win = FakeWindow(request=True, request_dots=PC_DOTS, ignore_request=True)
bot, logs = run(win, timeout=15.0)
check(f'request: no change after the card tap -> {forge.MAX_TAP_TRIES} card taps, then stop, no day mark',
      acts(win) == REQUEST_CARDS_MAX and bot.requests == 0 and bot.outcome == 'failed'
      and t('err_no_effect', what=t('what_request_card'), n=forge.MAX_TAP_TRIES) in bot.result
      and clean(win) and no_day_mark(bot), f'{acts(win)} {bot.result} {bot.cfg.request_day}')
fresh_settings()
win = FakeWindow(request=True, request_dots=PC_DOTS, drop_request_taps=1)
bot, logs = run(win, until=lambda w, b: b.requests == 1 and w.state == 'main', timeout=15.0)
check('request: card tap ignored once -> tapped again, claimed once, closed',
      acts(win) == ['request_btn', 'request_card', 'request_card', 'tap_close'] and bot.requests == 1
      and bot.outcome == 'stopped' and clean(win), f'{acts(win)} {bot.result}')


class SlowOpenWindow(FakeWindow):
    """Cú bấm nút Request được nhận nhưng popup mở chậm: 1 s màn phủ tối (popup đang mở) rồi mới hiện popup Request."""
    def click(self, bx, by, hold=None):
        super().click(bx, by, hold)
        if self.clicks and self.clicks[-1][1] == 'request_btn' and self.state == 'request' and 'popup' not in self.until:
            self.state = 'unknown'
            self.until['popup'], self.until['popup_state'] = time.time() + 1.0, 'request'


fresh_settings()
win = SlowOpenWindow(request=True, request_dots=PC_DOTS)
bot, logs = run(win, until=lambda w, b: b.requests == 1 and w.state == 'main', timeout=15)
check('request: popup opens slowly after an accepted tap -> no second tap on the button, no error, claimed',
      acts(win) == ['request_btn', 'request_card', 'tap_close'] and bot.requests == 1 and bot.outcome == 'stopped'
      and clean(win), f'{acts(win)} {bot.result}')


class FlickerWindow(FakeWindow):
    """Popup Request: game bỏ qua cú bấm thẻ, nhưng đúng một khung hình ngay sau cú bấm thiếu chấm (hiệu ứng chạm che
    chấm, khung chụp giữa lúc vẽ lại)."""
    def __init__(self, **kw):
        super().__init__(ignore_request=True, **kw)
        self.flickered = False

    def capture(self):
        if self.state == 'request' and not self.flickered and 'request_card' in acts(self):
            self.flickered = True
            dots, self.request_dots = self.request_dots, ()
            try:
                return super().capture()
            finally:
                self.request_dots = dots
        return super().capture()


# một khung lẻ hết chấm sau cú bấm thẻ (chấm hiện lại ngay): chưa tính là đã nhận, không nhớ ngày; chấm vẫn còn nên
# bấm lại như cú bị bỏ qua, rồi dừng
fresh_settings()
win = FlickerWindow(request=True, request_dots=PC_DOTS)
bot, logs = run(win, timeout=15.0)
check('request: dots missing on one frame after the card tap -> not counted, no day mark, tapped again, stop',
      win.flickered and acts(win) == REQUEST_CARDS_MAX and bot.requests == 0
      and no_day_mark(bot) and bot.outcome == 'failed' and clean(win), f'{acts(win)} {bot.result} {bot.cfg.request_day}')

# popup khác (Forge Level Up) hiện ngay sau cú bấm thẻ: chưa tính là đã nhận, đóng popup đó, chờ, không nhớ ngày
fresh_settings()
win = FakeWindow(request=True, request_dots=PC_DOTS, ignore_request=True, popup_on={'request_card': ('levelup', 0)})
bot, logs = run(win, until=lambda w, b: 'tap_close' in acts(w) and w.state == 'main', timeout=10)
check('request: popup instead after the card tap -> not counted, close it, cooldown, no day mark',
      acts(win) == ['request_btn', 'request_card', 'tap_close'] and bot.requests == 0 and bot.cooling('request')
      and no_day_mark(bot) and clean(win), f'{acts(win)} {bot.result} {bot.cfg.request_day}')

# chấm trên nút tắt ngay trước cú bấm (vẫn màn Rèn): không bấm, không dừng
win = FakeWindow()
bot = ForgeBot(win, Settings(), vision=VISION)
try:
    bot.claim_request(win.capture())
    err = None
except forge.BotError as e:
    err = e
check('request: button dot gone just before the tap -> no tap, no stop', not win.taps and err is None, f'{win.taps} {err}')


class MoveWindow(FakeWindow):
    """Popup Request: ngay trước cú bấm thẻ (lúc bot xem con trỏ chuột, sau khi đã đọc chấm), các chấm dời đi `shift`
    px (danh sách còn trượt) hoặc mất hẳn (`shift` = None)."""
    def __init__(self, shift, **kw):
        super().__init__(**kw)
        self.shift = shift

    def cursor_on_game(self):
        if self.state == 'request' and self.request_dots:
            if self.shift is None:
                self.request_dots, self.request = (), False
            else:
                self.request_dots = tuple(x + self.shift for x in self.request_dots)
        return super().cursor_on_game()


fresh_settings()
win = MoveWindow(None, request=True, request_dots=PC_DOTS)
bot, logs = run(win, timeout=2.5)
check('request: card dots gone just before the card tap -> no card tap, close, cooldown, no stop',
      acts(win) == ['request_btn', 'tap_close'] and bot.requests == 0 and bot.cooling('request')
      and bot.outcome == 'stopped' and clean(win) and no_day_mark(bot), f'{acts(win)} {bot.result}')
# danh sách còn trượt: chấm dời > 6 px nhưng vẫn còn -> không bấm thẻ, không báo "không có gì để nhận", đóng, chờ
fresh_settings()
win = MoveWindow(20, request=True, request_dots=PC_DOTS)
bot, logs = run(win, timeout=2.5)
check('request: card dots moved just before the card tap -> no card tap, no "nothing to claim" log, close, cooldown',
      acts(win) == ['request_btn', 'tap_close'] and bot.requests == 0 and bot.cooling('request')
      and not logged(logs, t('log_request_none')) and bot.outcome == 'stopped' and clean(win) and no_day_mark(bot),
      f'{acts(win)} {logs} {bot.result}')


class SlideWindow(FakeWindow):
    """Popup Request: danh sách thẻ còn trượt sang trái 12 px mỗi lần chụp trong `slides` lần chụp đầu sau khi mở."""
    def __init__(self, slides, **kw):
        super().__init__(**kw)
        self.slides = slides

    def capture(self):
        if self.state == 'request' and self.request_dots and self.slides > 0:
            self.slides -= 1
            self.request_dots = tuple(x - 12 for x in self.request_dots)
        return super().capture()


# popup vừa mở mà danh sách còn trượt: chờ đứng yên rồi mới đọc chấm -> vẫn nhận được
win = SlideWindow(8, request=True, request_dots=tuple(x + 95 for x in PC_DOTS[:4]))
bot, logs = run(win, until=lambda w, b: b.requests == 1 and w.state == 'main', timeout=10)
check('request: list still sliding after the popup opens -> waits until it stops, then claims',
      acts(win) == ['request_btn', 'request_card', 'tap_close'] and bot.requests == 1 and clean(win),
      f'{acts(win)} {logs} {bot.result}')

# công tắc tắt: chấm có cũng không bấm vùng nút Request
win = FakeWindow(request=True, request_dots=PC_DOTS)
bot, logs = run(win, timeout=1.5, claim_requests=False)
check('request off: dot on the button -> Request area never tapped', not win.taps and bot.requests == 0,
      str(win.taps))

# sau bán / FEVER / Mission (trước nâng cấp / Challenge: bài L1): kho đầy và nút Request có chấm -> bán trước, rồi mới
# nhận Request
win = FakeWindow(full=True, request=True, request_dots=PC_DOTS)
bot, logs = run(win, until=lambda w, b: b.requests == 1 and w.state == 'main', timeout=10, upgrade=False)
check('request: after sell (sell first)', acts(win) == ['storage', 'sell_all', 'request_btn', 'request_card',
                                                              'tap_close'] and clean(win), f'{acts(win)} {bot.result}')

# popup lạ hiện thay cho popup Request: dừng như mọi việc khác, không bấm gì thêm
win = FakeWindow(request=True, request_dots=PC_DOTS, popup_on={'request_btn': ('unknown', 0)})
bot, logs = run(win, timeout=10)
check('request: unknown popup instead of Request -> stop, no more taps', acts(win) == ['request_btn']
      and bot.outcome == 'failed' and bot.requests == 0, f'{acts(win)} {bot.result}')

# 17e) FEVER 100% nhưng vòng thể lực còn dưới STAMINA_MIN (chưa mệt hẳn): không bấm; hồi lại thì bấm 1 lần
win = FakeWindow(fever='100', low_stamina_for=1.5)
t0 = time.time()
bot, logs = run(win, until=lambda w, b: b.fevers == 1, timeout=10, upgrade=False)
check('fever: no tap while stamina < STAMINA_MIN, then tap once', acts(win) == ['fever'] and bot.fevers == 1
      and win.times[0] - t0 >= 1.5 and clean(win), f'{acts(win)} {win.violations} {bot.result}')

# 18) Tất cả cùng lúc + nhịp / vị trí click ngẫu nhiên: bán, Fever, Challenge, nâng cấp; mọi cú bấm trong nút
win = FakeWindow(full=True, fever='100', dots=4, lit=True, cards=[(1, 1), (2, 1), (3, 0)])
win.mission_queue, win.mission_at = [0, 60], time.time()
bot, logs = run(win, until=lambda w, b: b.sold and b.fevers and b.challenges and b.missions and b.upgrades == 2
                and w.state == 'main', timeout=40, tap_offset=True, tap_delay=True)
moved = sum(1 for (_, p) in win.raw if (round(p[0]), round(p[1])) not in
            {forge.STORAGE_TAP, forge.SELL_ALL, forge.FEVER_TAP, forge.CHALLENGE_LABEL, forge.CHALLENGE_BTN,
             forge.UPGRADE_BTN, forge.UPGRADE_CLOSE, forge.CONFIRM_BTN, forge.MISSION_TAP})
check('all tasks + random tap position / delay', bot.sold == 1 and bot.fevers == 1 and bot.challenges == 1
      and bot.missions == 1 and bot.upgrades == 2 and clean(win) and not during_run(win)
      and moved >= len(win.raw) // 2,
      f'{acts(win)} moved {moved}/{len(win.raw)} {win.violations} {bot.result}')

# 19) Vùng cấm: click() từ chối điểm trong Exchange / nút quay lại, kể cả khi màn hình đúng; không gửi cú bấm
win = FakeWindow()
bot = ForgeBot(win, Settings(), vision=VISION)
for point, zone, scr in (((87, 492), 'exchange', 'main'), ((20, 25), 'back', 'main'), ((233, 25), 'help', 'main'),
                         ((845, 99), 'mission', 'main'), ((47, 418), 'request', 'main'),
                         ((529, 390), 'retry_popup', 'challenge_failed'), ((91, 491), 'exchange', 'challenge_run')):
    try:
        bot.click(point, lambda im: True, 'test', scr)
        refused = False
    except forge.BotError as e:
        refused = t(forge.ZONE_KEYS[zone]) in str(e)
    check(f'click() refuses the {zone} area on {scr}', refused and win.raw == [], str(win.raw))

# 20) Dừng lần 1 giữa lượt nâng cấp: mua xong thẻ đang dở, đóng bảng rồi mới dừng (không mua tiếp)
win = FakeWindow(cards=[(1, 5), (2, 5), (3, 5)])
bot, logs = run(win, until=lambda w, b: b.upgrades >= 1, timeout=15)
buys = [w for w in acts(win) if w.startswith('buy')]
check('Stop once during upgrades: finish the purchase, close the panel, stop',
      bot.outcome == 'stopped' and 1 <= len(buys) <= 2 and acts(win)[-1] == 'close_upgrade' and win.state == 'main'
      and clean(win), f'{acts(win)} {bot.result}')

# 21) Dừng 2 lần: dừng ngay (bảng có thể còn mở)
win = FakeWindow(cards=[(1, 5), (2, 5), (3, 5)])
bot, logs = run(win, until=lambda w, b: b.upgrades >= 1, timeout=15, stop_twice=True)
check('Stop twice: stop at once', bot.outcome == 'stopped' and len([w for w in acts(win) if w.startswith('buy')]) <= 2,
      f'{acts(win)} {bot.result}')

# 22) Giới hạn thời gian
win = FakeWindow()
bot, logs = run(win, timeout=10, max_minutes=0.01)
check('max minutes -> done', bot.outcome == 'done' and bot.result == t('done_time', mins='0.01'), bot.result)

# 23) Tạm dừng / chạy tiếp: không bấm khi tạm dừng
win = FakeWindow()
logs = []
bot = ForgeBot(win, Settings(check_every=0.3, upgrade=False), on_log=lambda m, _l: logs.append(m), vision=VISION)
bot.start()
time.sleep(0.3)
bot.request_pause()
deadline = time.time() + 5
while not bot.paused and time.time() < deadline:
    time.sleep(0.05)
win.full = True
time.sleep(1.0)
idle = acts(win) == []
bot.resume()
deadline = time.time() + 10
while bot.sold == 0 and time.time() < deadline:
    time.sleep(0.05)
bot.stop()
bot.thread.join(10)
check('pause: no click while paused, resume sells', idle and bot.sold == 1 and bot.paused_secs >= 0.9,
      f'idle={idle} sold={bot.sold} paused={bot.paused_secs:.1f}')

# 24) Game bị thu nhỏ sau khi bán: chờ (không lỗi), mở lại thì chạy tiếp
win = FakeWindow(full=True, minimize_after_sell=1.5)
bot, logs = run(win, until=lambda w, b: b.sold == 1 and 0 < w.min_until < time.time() - 0.8, timeout=10, upgrade=False)
check('minimized -> wait, then continue', bot.outcome == 'stopped' and any(t('log_wait_minimized') in m for m in logs)
      and any(t('log_restored') in m for m in logs) and bot.paused_secs >= 1.0, f'{bot.result} {bot.paused_secs:.1f}')

# 25) Popup đã biết bị hộp thoại lạ phủ tối lên trên: dừng, không chạm Tap to close của popup bên dưới
win = FakeWindow()
threading.Timer(0.6, lambda: setattr(win, 'state', 'covered_levelup')).start()
bot, logs = run(win, timeout=10)
check('known popup under an unknown dialog -> stop, no tap', acts(win) == [] and bot.outcome == 'failed'
      and t('err_unknown_popup') in bot.result, f'{acts(win)} {bot.result}')
win = FakeWindow(full=True, sell_dialog=True)
bot, logs = run(win, timeout=10, upgrade=False)
check('dialog over Storage after Sell All -> stop, no Tap to close', acts(win) == ['storage', 'sell_all']
      and bot.outcome == 'failed' and bot.sold == 0, f'{acts(win)} {bot.result}')

# 26) Sau khi bấm Challenge hiện popup lạ (không phải hoạt cảnh toàn màn): dừng sau UNKNOWN_POPUP_WAIT, không chờ hết
# CHALLENGE_WAIT, không chạm gì
win = FakeWindow(dots=4, lit=True, challenge_result='unknown_tc', after_challenge=60)
t0 = time.time()
bot, logs = run(win, timeout=10, upgrade=False)
check('unknown popup after Challenge -> stop before the grace ends', acts(win) == ['challenge_label', 'challenge_btn']
      and bot.outcome == 'failed' and t('err_unknown_popup') in bot.result
      and time.time() - t0 < forge.CHALLENGE_WAIT + 1.5, f'{acts(win)} {bot.result} {time.time() - t0:.1f}s')

# 26b) Popup đã biết (Forge Level Up, Crafting, Request) hiện thay cho màn dự kiến sau cú bấm mở (chạy thật 12/12: bấm
# Upgrade -> Forge Level Up): không dừng, vòng chính đóng popup bằng Tap to close rồi làm lại việc đó; không bấm thêm gì
win = FakeWindow(cards=[(1, 1)], popup_on={'upgrade_btn': ('levelup', 0)})
bot, logs = run(win, until=lambda w, b: w.state == 'main' and b.upgrades >= 1, timeout=15)
check('upgrade: Forge Level Up instead of the panel -> close it, open Upgrade again, buy',
      acts(win)[:4] == ['upgrade_btn', 'tap_close', 'upgrade_btn', 'buy 1'] and bot.upgrades == 1
      and bot.outcome == 'stopped' and clean(win)
      and traced(bot, 'levelup popup appeared instead of the Upgrade panel: closing it first'), f'{acts(win)} {bot.result}')
# đúng như log chạy thật: cả 2 cú bấm Upgrade không mở bảng, Forge Level Up hiện 1.7 s sau cú đầu (sau cú bấm lại)
win = FakeWindow(cards=[(1, 1)], drop_upgrade_taps=2, popup_on={'upgrade_btn': ('levelup', 1.7)})
bot, logs = run(win, until=lambda w, b: w.state == 'main' and b.upgrades >= 1, timeout=20)
check('upgrade: Forge Level Up 1.7 s after the Upgrade tap -> no stop, close it, open Upgrade again, buy',
      acts(win)[:5] == ['upgrade_btn', 'upgrade_btn', 'tap_close', 'upgrade_btn', 'buy 1'] and bot.upgrades == 1
      and bot.outcome == 'stopped' and clean(win)
      and traced(bot, 'levelup popup appeared instead of the Upgrade panel: closing it first'), f'{acts(win)} {bot.result}')
win = FakeWindow(cards=[(1, 1)], popup_on={'upgrade_btn': ('unknown', 0)})
bot, logs = run(win, timeout=15)
check('upgrade: unknown popup instead of the panel -> still stop, no tap', acts(win) == ['upgrade_btn']
      and bot.outcome == 'failed', f'{acts(win)} {bot.result}')

win = FakeWindow(full=True, popup_on={'storage': ('levelup', 0)})
bot, logs = run(win, until=lambda w, b: b.sold == 1 and w.state == 'main', timeout=15, upgrade=False)
check('sell: Forge Level Up instead of Storage -> close it, open Storage again, Sell All once',
      acts(win) == ['storage', 'tap_close', 'storage', 'sell_all'] and win.sells == 1 and bot.sold == 1
      and bot.outcome == 'stopped' and clean(win), f'{acts(win)} {bot.result}')

# kho đã mở rồi Crafting Info phủ lên trước khi bấm Sell All (chưa bán gì): trả lại vòng chính, không dừng
win = FakeWindow(full=True, popup_on={'storage': ('crafting', 0.2)})
bot, logs = run(win, until=lambda w, b: b.sold == 1 and w.state == 'main', timeout=15, upgrade=False)
check('sell: popup covers Storage before Sell All -> close it, open Storage again, Sell All once',
      acts(win) == ['storage', 'tap_close', 'storage', 'sell_all'] and win.sells == 1 and bot.sold == 1
      and bot.outcome == 'stopped' and clean(win), f'{acts(win)} {bot.result}')

# sau Sell All kho đóng và Forge Level Up hiện: đóng nó, không bấm Sell All lần 2, không dừng (lượt này không đếm)
win = FakeWindow(full=True, popup_on={'sell_all': ('levelup', 0)})
bot, logs = run(win, until=lambda w, b: 'tap_close' in acts(w) and w.state == 'main', timeout=15, upgrade=False)
check('sell: Forge Level Up after Sell All -> close it, no second Sell All, no stop',
      acts(win) == ['storage', 'sell_all', 'tap_close'] and win.sells == 1 and bot.outcome == 'stopped' and clean(win),
      f'{acts(win)} {bot.result}')

win = FakeWindow(dots=4, lit=True, popup_on={'challenge_label': ('request', 0)})
bot, logs = run(win, until=lambda w, b: 'challenge_btn' in acts(w), timeout=15, upgrade=False)
check('challenge: Request popup instead of Promotion Rewards -> close it, open again, Challenge',
      acts(win)[:4] == ['challenge_label', 'tap_close', 'challenge_label', 'challenge_btn'] and clean(win),
      f'{acts(win)} {bot.result}')

# 27) Dừng lần 1 khi popup đang mở: đóng popup rồi mới dừng; Dừng 2 lần: không chạm gì
for twice in (False, True):
    win = FakeWindow(state='crafting')
    logs = []
    bot = ForgeBot(win, Settings(check_every=0.3), on_log=lambda m, _l: logs.append(m), vision=VISION)
    bot.stop()
    if twice:
        bot.stop()
    bot.start()
    bot.thread.join(10)
    want = [] if twice else ['tap_close']
    check(f'Stop {"twice" if twice else "once"} with a popup open -> {want or "no tap"}',
          acts(win) == want and bot.outcome == 'stopped' and clean(win), f'{acts(win)} {bot.result}')

# 28) Tạm dừng ngay khi bảng Upgrade vừa mở: đóng bảng, không ghi "không có thẻ nào", không chờ 2 phút; chạy tiếp thì mua
holder = {}
win = FakeWindow(cards=[(1, 2), (2, 1)], on_open=lambda: holder['bot'].request_pause() if not holder.get('done') else None)
logs = []
bot = holder['bot'] = ForgeBot(win, Settings(check_every=0.3), on_log=lambda m, _l: logs.append(m), vision=VISION)
bot.start()
deadline = time.time() + 10
while not bot.paused and time.time() < deadline:
    time.sleep(0.05)
paused_ok = bot.paused and acts(win) == ['upgrade_btn', 'close_upgrade'] and not bot.cooling('upgrade') \
    and not any(t('log_upgrade_none', mins=f'{forge.UPGRADE_COOLDOWN / 60:g}') in m for m in logs)
holder['done'] = True
bot.resume()
deadline = time.time() + 15
while bot.upgrades < 3 and time.time() < deadline:
    time.sleep(0.05)
bot.stop()
bot.thread.join(15)
check('pause with the Upgrade panel open: close, no cooldown, buys after resume', paused_ok and bot.upgrades == 3
      and clean(win), f'{acts(win)} upgrades={bot.upgrades} {bot.result}')

# 29) Lịch sử
rows = forge.read_history()
check('history rows written', len(rows) >= 20 and set(forge.HISTORY_FIELDS) <= set(rows[0]), f'{len(rows)} rows')
check('history: requests is the last column and counted',
      forge.HISTORY_FIELDS[-1] == 'requests' and any(r.get('requests') == '1' for r in rows), str(forge.HISTORY_FIELDS))
# history.csv của bản cũ (chưa có cột requests): viết thêm một dòng mới thì các dòng cũ vẫn đọc được
saved_history = forge.HISTORY
forge.HISTORY = os.path.join(c.LOGS, 'history_old.csv')
try:
    old = forge.HISTORY_FIELDS[:-1]
    with open(forge.HISTORY, 'w', newline='', encoding='utf-8') as f:
        f.write(','.join(old) + '\n' + '2026-12-01 10:00:00,5.0,3,4,1,0,stopped,Stopped.,2\n')
    bot = ForgeBot(FakeWindow(), Settings(), vision=VISION)
    bot.started, bot.requests, bot.outcome = forge.datetime.now(), 2, 'stopped'
    bot.write_history()
    hist = forge.read_history()
    check('history: old file without the requests column still reads, new row has it',
          len(hist) == 2 and hist[1]['sold'] == '3' and hist[1]['missions'] == '2' and hist[1]['requests'] == ''
          and hist[0]['requests'] == '2', str(hist))
finally:
    forge.HISTORY = saved_history

# 30) Ảnh thật (calib/): kho đầy u01 -> Storage u12 -> Sell All -> 0167; nâng cấp u11 -> 0001 -> 0151 (hết mũi tên);
# đóng bảng -> u07 (không còn mũi tên, đang Fever)
if not c.HAVE_CALIB:
    print('SKIP calib/ not found: real-frame scenario skipped')
else:
    F = {n: c.calib_frame(n) for n in ('u01', 'u12', 167, 'u11', 1, 151, 'u07')}

    class RealWindow(FakeWindow):
        def __init__(self):
            super().__init__(full=True, fever='100', cards=[(1, 1)], frames=self.pick)
            self.step = 'u01'

        def pick(self, _):
            return F[self.step]

        def click(self, bx, by, hold=None):
            p = (bx, by)
            self.taps.append((self.step, p))
            self._check_zone(p)
            S = forge.SPREAD
            if self.step == 'u01' and near(p, forge.STORAGE_TAP, S['storage']):
                self._record('storage', p)
                self.step = 'u12'
            elif self.step == 'u12' and near(p, forge.SELL_ALL, S['sell_all']):
                self._record('sell_all', p)
                self.step = 167
            elif self.step == 167 and near(p, forge.UPGRADE_BTN, S['upgrade_btn']):
                self._record('upgrade_btn', p)
                self.step = 'u11'
            elif self.step in ('u11', 1) and near(p, (150 + forge.PRICE_TAP_DX, forge.PRICE_TAP_Y), (8, 6)):
                self._record('buy', p)
                self.step = 1 if self.step == 'u11' else 151
            elif self.step == 151 and near(p, forge.UPGRADE_CLOSE, S['close_upgrade']):
                self._record('close_upgrade', p)
                self.step = 'u07'
            else:
                self._stray(p)

        def drag_h(self, bx0, bx1, by):
            self.taps += [(self.step, (bx0, by)), (self.step, (bx1, by))]
            self.drags += 1

    win = RealWindow()
    bot, logs = run(win, until=lambda w, b: w.step == 'u07', timeout=30)
    check('calib frames: sell, buy 2 upgrades, close', acts(win) == ['storage', 'sell_all', 'upgrade_btn', 'buy', 'buy',
                                                                      'close_upgrade']
          and bot.sold == 1 and bot.upgrades == 2 and win.drags == 1 and clean(win), f'{acts(win)} {bot.result}')

    # Mua xong mà thẻ vẫn ở chỗ cũ (game chưa / không xếp lại): chỉ giá đổi (1.16M -> 1.17M, chữ thật của thẻ bên cạnh)
    # vẫn tính là đã mua; mua tiếp đúng thẻ đó, hết mũi tên (0151) thì đóng bảng
    same_place = F['u11'].copy()
    same_place[455:487, 41:138] = F['u11'][455:487, 210:307]
    F['in_place'] = same_place

    class InPlaceWindow(RealWindow):
        def __init__(self):
            super().__init__()
            self.step = 'u11'

        def click(self, bx, by, hold=None):
            p = (bx, by)
            self.taps.append((self.step, p))
            self._check_zone(p)
            if self.step in ('u11', 'in_place') and near(p, (150 + forge.PRICE_TAP_DX, forge.PRICE_TAP_Y), (8, 6)):
                self._record('buy', p)
                self.step = 'in_place' if self.step == 'u11' else 151
            elif self.step == 151 and near(p, forge.UPGRADE_CLOSE, forge.SPREAD['close_upgrade']):
                self._record('close_upgrade', p)
                self.step = 'u07'
            else:
                self._stray(p)

    win = InPlaceWindow()
    bot, logs = run(win, until=lambda w, b: w.step == 'u07', timeout=30)
    check('calib: bought card stays in place (only the price changes) -> counted, no stop',
          acts(win) == ['buy', 'buy', 'close_upgrade'] and bot.upgrades == 2 and clean(win)
          and t('err_upgrade_no_change') not in (bot.result or ''), f'{acts(win)} {bot.result}')

# 30b) Giả lập (via_adb = True, như Auto Repeat Battle): gọi prepare() một lần, ghi cách chụp / bấm, không chờ chuột thật
# (chuột thật cứ di trên cửa sổ giả lập: bản Steam sẽ dừng err_pointer), mua nâng cấp như bản Steam với đúng một lần kéo
# ngang drag_h; game bị thu nhỏ + Tự mở lại -> restore_emulator (không phải restore_no_focus của Steam)
moving = iter(range(10 ** 6))
win = FakeWindow(cards=[(1, 2), (2, 1), (3, 0), (4, 1), (5, 0), (6, 0), (7, 1)])
win.via_adb = True
prepared = []
win.prepare = lambda: prepared.append(1) or {'capture': 'MuMu', 'capture_ms': 12, 'touch': 'MaaTouch'}
win.cursor_on_game = lambda: (next(moving) % 900, 300)
bot, logs = run(win, until=lambda w, b: w.state == 'main' and not w.badge and b.upgrades >= 5, timeout=30)
check('emulator: prepare once, methods logged, real mouse ignored, upgrades with one drag_h',
      prepared == [1] and logged(logs, t('log_emu_methods', capture='MuMu', ms=12, touch='MaaTouch'))
      and callable(getattr(win, 'on_fallback', None)) and bot.upgrades == 5 and win.drags == 1
      and t('err_pointer') not in (bot.result or '') and bot.outcome == 'stopped' and clean(win),
      f'prepare={prepared} drags={win.drags} upgrades={bot.upgrades} {bot.result} {logs[:2]}')
restored = []


def fake_restore(w, on_restored=None):
    restored.append(w)
    w.min_until = 0
    if on_restored:
        on_restored()


real_restore = forge.restore_emulator
forge.restore_emulator = fake_restore
try:
    win = FakeWindow(full=True, minimize_after_sell=5.0)
    win.via_adb = True
    bot, logs = run(win, until=lambda w, b: b.sold == 1 and bool(restored), timeout=10, upgrade=False, auto_restore=True)
finally:
    forge.restore_emulator = real_restore
check('emulator: minimized + auto restore -> restore_emulator, no Steam restore, no waiting',
      restored and restored[0] is win and win.restores == 0 and logged(logs, t('log_auto_restored'))
      and not logged(logs, t('log_wait_minimized')) and bot.outcome == 'stopped', f'{len(restored)} {win.restores} {logs}')

# L) Sau khi thua (Đại ca chọn 17/12): Back, xem bảng Upgrade (kể cả khi nút không có mũi tên), còn thẻ có giá thì chờ
# đủ tiền mua nốt rồi mới đánh lại; mọi thẻ đã "Complete" / "Unlocks at Lv. N" thì lần thua sau bấm Retry (và Confirm
# nếu game hỏi lại) tới khi thắng; thua LOSS_STREAK_MAX lần liên tiếp thì Back rồi dừng báo lỗi. Lần thua đầu sau một
# trận thắng luôn bấm Back
LOCKED = [(10 + i, 0, 'complete' if i % 3 == 2 else 'lock') for i in range(7)]   # 7 thẻ đã mua hết (5 thẻ thấy trọn)
saved_times = forge.CHALLENGE_RETRY, forge.UPGRADE_COOLDOWN, forge.ARROW_LOOK
# ARROW_LOOK 0.4 (thật 0.8): mỗi lượt xem bảng sau khi thua chờ nó 2 lần; thẻ của bài L không nhấp nháy, vẫn dài hơn nhịp
# mờ nhất (< 0.3 s). Trận Challenge ngắn (FAST_FIGHT, như L8) ở mọi bài không đo thời gian đếm ngược / màn đánh
forge.CHALLENGE_RETRY, forge.UPGRADE_COOLDOWN, forge.ARROW_LOOK = 1.0, 1.0, 0.4
FAST_FIGHT = dict(countdown=0.2, run_for=0.3)


def preset(verdict='bought', unsure=0, after_loss=True, then=None):
    """setup() của run(): trạng thái "sau khi thua" đặt sẵn (thay cho cả chuỗi thua / xem bảng)."""
    def setup(b):
        b._after_loss, b._verdict, b._unsure_checks = after_loss, verdict, unsure
        if then:
            then(b)
    return setup


def logged_count(logs, text):
    return sum(text in m for m in logs)


try:
    # L1) Request trước nâng cấp / Challenge: nút Request có chấm + nút Upgrade có mũi tên + 4/4
    bot = ForgeBot(FakeWindow(dots=4), Settings(), on_log=lambda m, _l: None, vision=VISION)
    frame = c.main_frame(badge=True, dots=4, request=True)
    check('L1 Request dot + Upgrade arrow + 4/4: Request first', bot.next_job(frame) == bot.claim_request,
          str(bot.next_job(frame)))
    bot._cool['request'] = time.time() + 60
    check('L1 ... Request cooling: Upgrade next', bot.next_job(frame) == bot.open_upgrade, str(bot.next_job(frame)))
    win = FakeWindow(request=True, request_dots=PC_DOTS, cards=[(1, 1)] + LOCKED)
    bot, logs = run(win, until=lambda w, b: b.requests == 1 and b.upgrades == 1 and w.state == 'main', timeout=20,
                    challenge=False)
    a = acts(win)
    check('L1 full loop: Request claimed before the Upgrade panel opens',
          'request_btn' in a and 'upgrade_btn' in a and a.index('request_btn') < a.index('upgrade_btn') and clean(win),
          f'{a} {win.violations} {bot.result}')

    # L2) Thua khi còn thẻ giá đỏ (chưa đủ tiền): Back, mở bảng dù nút không có mũi tên, không đánh lại khi còn thẻ có
    # giá (kể cả sau CHALLENGE_RETRY), đủ tiền thì mua, xem lại, mua hết thì mới đánh, thắng
    win = FakeWindow(dots=4, lit=True, outcomes=('failed', 'success'), cards=[(1, 1), (2, 1)] + LOCKED[:5], left=(1, 2),
                     money_at=12.0, **FAST_FIGHT)
    bot, logs = run(win, until=lambda w, b: b.challenges == 1 and w.state == 'main', timeout=40)
    a = acts(win)
    first_buy = next((i for i, w in enumerate(a) if w.startswith('buy')), None)
    labels = [i for i, w in enumerate(a) if w == 'challenge_label']
    check('L2 loss with red prices: Back, forced open without the arrow, no Challenge until bought, then win',
          a[:4] == ['challenge_label', 'challenge_btn', 'back', 'upgrade_btn'] and win.times[3] < win.money_at
          and first_buy is not None and a[:first_buy].count('upgrade_btn') >= 3 and len(labels) == 2
          and labels[1] > max(i for i, w in enumerate(a) if w.startswith('buy'))
          and win.times[labels[1]] >= win.money_at and sorted(w for w in a if w.startswith('buy')) == ['buy 1', 'buy 2']
          and bot.upgrades == 2 and bot.challenge_fails == 1 and bot.challenges == 1 and 'retry' not in a
          and clean(win), f'{a} {win.violations} {bot.result}')
    check('L2 verdict lines: "still priced" once, then "all bought"',
          logged_count(logs, t('log_upgrades_left')) == 1 and logged_count(logs, t('log_upgrades_all_bought')) == 1
          and not logged(logs, t('log_upgrade_none', mins=f'{forge.UPGRADE_COOLDOWN / 60:g}')), str(logs))

    # L3) Thua khi đã mua hết: Back, xem bảng (đã mua hết), đánh lại; lần thua thứ 2 bấm Retry đúng 1 lần, trận đánh
    # lại thắng -> Confirm; đếm 2 lần thua, chuỗi thua về 0
    win = FakeWindow(dots=4, lit=True, outcomes=('failed', 'failed', 'success'), cards=LOCKED, **FAST_FIGHT)
    bot, logs = run(win, until=lambda w, b: b.challenges == 1 and w.state == 'main', timeout=30)
    a = acts(win)
    check('L3 everything bought: Back, check, fight; 2nd loss -> one Retry, win, Confirm',
          a == ['challenge_label', 'challenge_btn', 'back', 'upgrade_btn', 'close_upgrade', 'challenge_label',
                'challenge_btn', 'retry', 'confirm', 'tap_close'] and bot.challenge_fails == 2 and bot.challenges == 1
          and bot._loss_streak == 0 and len(win.retry_allowed) == 1 and not during_run(win) and clean(win)
          and logged(logs, t('log_upgrades_all_bought')) and logged(logs, t('log_challenge_lost_retry', n=2, streak=2)),
          f'{a} {win.violations} {bot.result}')

    # L4) Hộp thoại hỏi lại sau Retry: Confirm -> trận; lúc mờ không bấm; hộp thoại không có Retry trước -> popup lạ,
    # không bấm; hộp thoại tự tắt ngay trước cú bấm -> không bấm, không lỗi
    LOST2 = dict(dots=4, lit=True, outcomes=('failed', 'failed', 'success'), cards=LOCKED, **FAST_FIGHT)
    win = FakeWindow(retry_dialog='lit', **LOST2)
    bot, logs = run(win, until=lambda w, b: b.challenges == 1 and w.state == 'main', timeout=30)
    a = acts(win)
    check('L4 confirm dialog: Retry -> Confirm -> battle -> win',
          a[-5:] == ['challenge_btn', 'retry', 'retry_confirm', 'confirm', 'tap_close'] and bot.challenges == 1
          and logged(logs, t('log_retry_confirm')) and clean(win), f'{a} {win.violations} {bot.result}')
    win = FakeWindow(retry_dialog='fade', dialog_fade=1.0, **LOST2)
    bot, logs = run(win, until=lambda w, b: b.challenges == 1 and w.state == 'main', timeout=30)
    a = acts(win)
    confirm_at = win.times[a.index('retry_confirm')] if 'retry_confirm' in a else None
    check('L4 dialog still fading: no tap until it is lit, then one Confirm',
          a.count('retry_confirm') == 1 and confirm_at is not None and confirm_at - win.dialog_at >= 1.0
          and bot.challenges == 1 and clean(win),
          f'{a} {win.violations} {bot.result}')
    win = FakeWindow(retry_dialog='lit')
    threading.Timer(0.6, lambda: setattr(win, 'state', 'retry_confirm')).start()
    bot, logs = run(win, timeout=10)
    check('L4 confirm dialog without a Retry before it -> unknown popup, no tap',
          acts(win) == [] and not win.taps and bot.outcome == 'failed' and t('err_unknown_popup') in bot.result,
          f'{win.taps} {bot.result}')
    win = FakeWindow(retry_dialog='vanish', **LOST2)
    bot, logs = run(win, until=lambda w, b: b.challenges == 1 and w.state == 'main', timeout=30)
    a = acts(win)
    check('L4 dialog gone right before the Confirm tap -> no tap, no error, battle goes on',
          'retry' in a and 'retry_confirm' not in a and bot.challenges == 1 and bot.outcome == 'stopped' and clean(win),
          f'{a} {win.violations} {bot.result}')

    # L5) Retry bị bỏ qua 2 lần -> cú thứ 3 được; luôn bị bỏ qua -> err_no_effect; trận đánh rồi về màn Rèn / về màn
    # Rèn ngay (không có trận trong CHALLENGE_WAIT) -> err_unexpected
    win = FakeWindow(drop_retry_taps=2, **LOST2)
    bot, logs = run(win, until=lambda w, b: b.challenges == 1 and w.state == 'main', timeout=30)
    check('L5 Retry ignored twice -> 3 taps, win, loss counted once',
          acts(win).count('retry') == 3 and bot.challenges == 1 and bot.challenge_fails == 2 and clean(win)
          and traced(bot, f'Retry tap ignored, tapping again (try 3/{forge.MAX_TAP_TRIES})'),
          f'{acts(win)} {win.violations} {bot.result}')
    win = FakeWindow(drop_retry_taps=99, **LOST2)
    bot, logs = run(win, timeout=30)
    check(f'L5 Retry always ignored -> {forge.MAX_TAP_TRIES} taps, err_no_effect',
          acts(win).count('retry') == forge.MAX_TAP_TRIES and bot.outcome == 'failed' and bot.challenge_fails == 1
          and t('err_no_effect', what='Retry', n=forge.MAX_TAP_TRIES) in bot.result, f'{acts(win)} {bot.result}')
    for name, to in (('battle seen, then forge screen', 'run_main'), ('forge screen, no battle', 'main')):
        win = FakeWindow(retry_to=to, **dict(LOST2, run_for=0.8))    # 'run_main': trận đủ dài để chắc chắn thấy
        bot, logs = run(win, timeout=30)
        a = acts(win)
        gap = time.time() - win.times[a.index('retry')] if 'retry' in a else 0
        check(f'L5 after Retry: {name} -> err_unexpected (Retry)',
              a[-1:] == ['retry'] and bot.outcome == 'failed'
              and t('err_unexpected', what='Retry', seen=t('scr_main')) in bot.result
              and (to != 'main' or gap >= forge.CHALLENGE_WAIT), f'{a} {bot.result} gap={gap:.1f}')

    # L6) Dừng / Tạm dừng trên popup thua khi đã mua hết: Back (không Retry); Dừng lúc hộp thoại hỏi lại đang mở:
    # không bấm Confirm, 'stopped'
    def fail_popup():
        w = FakeWindow(state='challenge_failed', dots=4, cards=LOCKED)
        w.lost_since_win = w.checked_since_back = True      # sự thật khớp với trạng thái đặt sẵn
        return w
    win = fail_popup()
    bot, logs = run(win, until=lambda w, b: 'retry' in acts(w), timeout=10, setup=preset())
    check('L6 (control) everything bought, failed popup -> Retry', acts(win)[:1] == ['retry'] and clean(win),
          f'{acts(win)} {bot.result}')
    win = fail_popup()
    bot, logs = run(win, timeout=10, setup=preset(then=lambda b: b.stop()))
    check('L6 Stop on the failed popup (everything bought) -> Back, stopped',
          acts(win) == ['back'] and bot.outcome == 'stopped' and clean(win), f'{acts(win)} {bot.result}')
    win = fail_popup()
    paused = []
    bot, logs = run(win, until=lambda w, b: b.paused and not paused.append(True), timeout=10,
                    setup=preset(then=lambda b: b.request_pause()))
    check('L6 Pause on the failed popup (everything bought) -> Back, paused on the forge',
          acts(win) == ['back'] and paused and clean(win), f'{acts(win)} {bot.result}')
    win = FakeWindow(retry_dialog='fade', dialog_fade=30.0, **LOST2)
    bot, logs = run(win, until=lambda w, b: w.state == 'retry_confirm', timeout=30)
    check('L6 Stop while the confirm dialog is open -> no Confirm, stopped',
          acts(win)[-1:] == ['retry'] and bot.outcome == 'stopped' and clean(win), f'{acts(win)} {bot.result}')

    # L7) Hết giờ trên popup thua khi đã mua hết: Back, rồi done_time
    win = fail_popup()
    bot, logs = run(win, timeout=10, setup=preset(), max_minutes=0.0001)
    check('L7 time limit on the failed popup -> Back, done',
          acts(win) == ['back'] and bot.outcome == 'done' and clean(win), f'{acts(win)} {bot.result}')

    # L8) Thua 10 lần liên tiếp: Back lần thứ 10 rồi dừng báo lỗi, bộ đếm hiện 10, không đánh lần 11. Thua, thắng, thua
    # (chuỗi thua đếm lại sau khi thắng): không dừng
    shown = []
    win = FakeWindow(dots=4, lit=True, outcomes=('failed',) * forge.LOSS_STREAK_MAX + ('success',), cards=LOCKED,
                     countdown=0.2, run_for=0.3)
    bot, logs = run(win, timeout=60, on_update=lambda b: shown.append(b.challenge_fails))
    a = acts(win)
    check(f'L8 {forge.LOSS_STREAK_MAX} losses in a row -> Back on the last, stop with an error, counter shows 10',
          bot.outcome == 'failed' and t('err_challenge_lost_streak', n=forge.LOSS_STREAK_MAX) in bot.result
          and bot.challenge_fails == forge.LOSS_STREAK_MAX and forge.LOSS_STREAK_MAX in shown
          and a.count('back') == 2 and a.count('retry') == forge.LOSS_STREAK_MAX - 2 and a.count('challenge_label') == 2
          and a[-1] == 'back' and win.outcomes == ['success'] and clean(win), f'{a} {shown[-3:]} {bot.result}')
    saved_max = forge.LOSS_STREAK_MAX
    forge.LOSS_STREAK_MAX = 3
    try:
        win = FakeWindow(dots=4, lit=True, outcomes=('failed', 'failed', 'success') * 2, cards=LOCKED, countdown=0.2,
                         run_for=0.3, win_rearm=True)
        # dừng ngay khi thắng lần 2 (không chờ màn Rèn: win_rearm làm bot đánh tiếp chỉ ~30 ms sau tap_close, nhịp hỏi
        # 50 ms của run() có thể lỡ rồi chạy tới hết timeout)
        bot, logs = run(win, until=lambda w, b: b.challenges >= 2, timeout=40)
    finally:
        forge.LOSS_STREAK_MAX = saved_max
    a = acts(win)
    check('L8 2 losses, a win, 2 losses (limit 3) -> no stop, streak counted again after the win',
          bot.outcome == 'stopped' and bot.challenge_fails == 4 and bot.challenges == 2 and a.count('back') == 2
          and a.count('retry') == 2 and clean(win), f'{a} {bot.result}')

    # L9) Không kẹt: sau khi thua, xem bảng dù Upgrade đang chờ UPGRADE_COOLDOWN; lần xem mua được thẻ cuối có giá ->
    # xem lại -> đã mua hết -> đánh (nút Upgrade không có mũi tên)
    bot = ForgeBot(FakeWindow(dots=4), Settings(), on_log=lambda m, _l: None, vision=VISION)
    frame = c.main_frame(badge=False, dots=4)
    bot._after_loss, bot._cool['upgrade'] = True, time.time() + 60
    jobs = []
    for verdict, unsure, cool in (('due', 0, True), ('priced', 0, True), ('priced', 0, False), ('unsure', 1, True),
                                  ('unsure', 1, False), ('unsure', 2, False), ('bought', 0, True)):
        bot._verdict, bot._unsure_checks = verdict, unsure
        bot._cool['upgrade'] = time.time() + 60 if cool else 0.0
        job = bot.next_job(frame)
        jobs.append(getattr(job, '__name__', None))
    check('L9 next_job after a loss: due/priced/unsure checks, Challenge only when bought or unsure twice',
          jobs == ['open_upgrade', None, 'open_upgrade', None, 'open_upgrade', 'challenge', 'challenge'], str(jobs))
    win = FakeWindow(dots=4, lit=True, outcomes=('failed', 'success'), cards=[(1, 1)] + LOCKED[:6], badge_off=True,
                     **FAST_FIGHT)
    bot, logs = run(win, until=lambda w, b: b.challenges == 1 and w.state == 'main', timeout=30,
                    setup=lambda b: b._cool.__setitem__('upgrade', time.time() + 600))
    a = acts(win)
    check('L9 loss while Upgrade cools down: check opens anyway, buys the last card, re-check, fight, win',
          a == ['challenge_label', 'challenge_btn', 'back', 'upgrade_btn', 'buy 1', 'close_upgrade', 'upgrade_btn',
                'close_upgrade', 'challenge_label', 'challenge_btn', 'confirm', 'tap_close'] and bot.challenges == 1
          and clean(win), f'{a} {win.violations} {bot.result}')

    # L10) Tắt Challenge sau khi bắt đầu trên popup thua: Back, không ép mở bảng Upgrade (tắt Mua nâng cấp: 10b / 10c)
    win = FakeWindow(state='challenge_failed', dots=4, cards=LOCKED)
    bot, logs = run(win, timeout=3.0, challenge=False)
    check('L10 Challenge off, started on a failed popup -> Back only, no forced Upgrade open',
          acts(win) == ['back'] and bot._after_loss and clean(win), f'{acts(win)} {bot.result}')

    # L11) Lượt xem bảng bị Dừng / Tạm dừng / popup ngắt: kết luận giữ nguyên; mua xong rồi popup hiện -> 'due'
    win = FakeWindow(state='upgrade', cards=LOCKED)
    bot, logs = run(win, timeout=10, setup=preset('unsure', 1, then=lambda b: b.stop()))
    check('L11 check interrupted by Stop -> verdict unchanged',
          acts(win) == ['close_upgrade'] and (bot._verdict, bot._unsure_checks) == ('unsure', 1)
          and not bot.cooling('upgrade'), f'{acts(win)} {bot._verdict} {bot._unsure_checks} {bot.result}')
    win = FakeWindow(state='upgrade', cards=LOCKED)
    bot, logs = run(win, until=lambda w, b: b.paused, timeout=10, setup=preset('unsure', 1,
                                                                             then=lambda b: b.request_pause()))
    check('L11 check interrupted by Pause -> verdict unchanged',
          acts(win) == ['close_upgrade'] and (bot._verdict, bot._unsure_checks) == ('unsure', 1),
          f'{acts(win)} {bot._verdict} {bot._unsure_checks} {bot.result}')
    win = FakeWindow(state='upgrade', cards=LOCKED)
    threading.Timer(0.2, lambda: setattr(win, 'state', 'crafting')).start()
    at_close = []
    bot, logs = run(win, until=lambda w, b: 'tap_close' in acts(w) and not at_close.append((b._verdict,
                                                                                           b._unsure_checks)),
                    timeout=10, setup=preset('unsure', 1))
    check('L11 check interrupted by a popup -> verdict unchanged', at_close[:1] == [('unsure', 1)],
          f'{acts(win)} {at_close} {bot.result}')
    win = FakeWindow(state='upgrade', cards=[(1, 1)] + LOCKED[:6], popup_on={'buy 1': ('crafting', 0)})
    at_close = []
    bot, logs = run(win, until=lambda w, b: 'tap_close' in acts(w) and not at_close.append((b._verdict,
                                                                                           b._unsure_checks)),
                    timeout=10, setup=preset('priced'))
    check("L11 purchase, then a popup -> verdict 'due'", acts(win)[:2] == ['buy 1', 'tap_close']
          and at_close[:1] == [('due', 0)], f'{acts(win)} {at_close} {bot.result}')

    # L12) Forge Level Up sau khi thua: xem lại bảng Upgrade (thẻ mới mở); chưa thua thì không
    win = FakeWindow(state='levelup', cards=LOCKED)
    bot, logs = run(win, until=lambda w, b: 'close_upgrade' in acts(w), timeout=15, setup=preset())
    check('L12 level-up popup after a loss -> close it, check the Upgrade panel again',
          acts(win) == ['tap_close', 'upgrade_btn', 'close_upgrade'] and bot._verdict == 'bought' and clean(win),
          f'{acts(win)} {bot._verdict} {bot.result}')
    win = FakeWindow(state='levelup', cards=LOCKED)
    bot, logs = run(win, timeout=2.0)
    check('L12 level-up popup with no loss -> close it only', acts(win) == ['tap_close'], f'{acts(win)} {bot.result}')

    # L14) upgrades_left luôn None (không chắc): xem bảng 2 lần rồi vẫn đánh; thua thì Back, không bao giờ Retry
    class UnsureVision(forge.Vision):
        def upgrades_left(self, img):
            return None
    win = FakeWindow(**LOST2)
    bot, logs = run(win, until=lambda w, b: b.challenges == 1 and w.state == 'main', timeout=40,
                    vision=UnsureVision())
    a = acts(win)
    check('L14 unsure panel: 2 checks, then fight; a loss gets Back, never Retry',
          a.count('back') == 2 and 'retry' not in a and a.count('upgrade_btn') == 4 and bot.challenges == 1
          and logged_count(logs, t('log_upgrades_unsure', mins=f'{forge.UPGRADE_COOLDOWN / 60:g}')) == 2
          and logged_count(logs, t('log_upgrades_unsure_fight')) == 2 and clean(win), f'{a} {bot.result}')
finally:
    forge.CHALLENGE_RETRY, forge.UPGRADE_COOLDOWN, forge.ARROW_LOOK = saved_times

# 31) Nút Retry: chỉ bấm trên popup thua, chỉ khi đúng thật (retry_ok: đã Back từ lần thắng gần nhất, rồi đã xem bảng
# Upgrade, không còn thẻ có giá); không bao giờ bấm Retry của màn đang đánh (bài L13)
retry_taps = [(i, st, p) for i, w in enumerate(WINDOWS) for st, p in w.taps
              if in_retry(p) and (st, p) not in w.retry_allowed]
legit = [(i, st, p) for i, w in enumerate(WINDOWS) for st, p in w.retry_allowed]
check('Retry only when every upgrade is bought, only on the failed popup, never on the battle screen',
      not retry_taps and legit and all(st == 'challenge_failed' for _, st, _ in legit) and len(WINDOWS) >= 30
      and sum(len(w.taps) for w in WINDOWS) > 100,
      f'{retry_taps} ({len(legit)} allowed, {len(WINDOWS)} windows, {sum(len(w.taps) for w in WINDOWS)} taps)')
# chính phép kiểm trên bắt được cú bấm vào Retry (cửa sổ thử, không tính vào WINDOWS): màn đánh, popup thua chưa có lần
# Back nào, popup thua khi còn thẻ có giá
probe = []
for state, point, kw in (('run', (91, 491), {}), ('challenge_failed', (529, 390), {}),
                         ('challenge_failed', forge.RETRY_BTN, dict(cards=[(1, 1)] + LOCKED))):
    pw = FakeWindow(state=state, **kw)
    pw.lost_since_win = pw.checked_since_back = bool(kw)
    WINDOWS.remove(pw)
    try:
        pw.click(*point)
    except AssertionError:
        pass
    probe.append(bool(pw.taps) and in_retry(pw.taps[0][1]) and not pw.retry_allowed and bool(pw.violations)
                 and bool(during_run(pw)) == (state == 'run'))
check('Retry / run-screen tap detector flags taps', all(probe), str(probe))

# 32) wait_for / settle trên giả lập (ADB): khoảng nghỉ giữa hai lần chụp = 0.1 s trừ thời gian chụp (như Secret Shop);
# cửa sổ Steam nghỉ đủ 0.1 s; giới hạn chờ và thời gian đứng yên giữ nguyên. Đồng hồ giả chỉ tăng trong lúc nghỉ và lúc chụp.
class _Clock:
    def __init__(self):
        self.now, self.naps = 1000.0, []

    def time(self):
        return self.now

    def wait(self, s):
        self.naps.append(round(s, 3))
        self.now += s
        return False


def _poll(adb, capture_ms, use_settle=False):
    clock = _Clock()
    bot = ForgeBot.__new__(ForgeBot)
    bot.adb = adb
    bot._stop_now = clock

    class _Win:
        last_capture_ms = capture_ms
    bot.win = _Win()
    frame = np.zeros((40, 40, 3), np.uint8)

    def grab(timeout=15.0):
        clock.now += capture_ms / 1000.0
        return frame
    bot.grab = grab

    class _Vision:
        @staticmethod
        def screen(img):
            return 'main'
    bot.vision = _Vision()
    real_time = forge.time
    forge.time = clock
    try:
        if use_settle:
            bot.settle('main', (0, 0, 40, 40), timeout=3.0, hold=0.5)
        else:
            bot.wait_for(lambda im: False, 1.0)
    finally:
        forge.time = real_time
    return clock.naps, clock.now - 1000.0


_fast, _fast_t = _poll(True, 40.0)
_slow, _slow_t = _poll(True, 300.0)
_steam, _steam_t = _poll(False, 40.0)
_sfast, _sfast_t = _poll(True, 40.0, use_settle=True)
_ssteam, _ssteam_t = _poll(False, 40.0, use_settle=True)
check('ADB wait_for / settle nap = interval minus capture time; Steam keeps the full interval; limits unchanged',
      set(_fast) == {0.06} and _slow == [] and set(_steam) == {0.1} and set(_sfast) == {0.06}
      and set(_ssteam) == {0.1} and 1.0 <= _fast_t < 1.1 and 1.0 <= _slow_t < 1.3 and 1.0 <= _steam_t < 1.15
      and 0.5 <= _sfast_t < 0.65 and 0.5 <= _ssteam_t < 0.7,
      f'{_fast[:2]} {_slow} {_steam[:2]} {_sfast[:2]} {_ssteam[:2]} '
      f'{_fast_t:.2f}/{_slow_t:.2f}/{_steam_t:.2f}/{_sfast_t:.2f}/{_ssteam_t:.2f}s')

if __name__ == '__main__':
    sys.exit(0 if c.report(results) else 1)
