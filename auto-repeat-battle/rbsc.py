"""Repeat Battle (Specialty Change) - engine đánh lặp một bàn cho các nhiệm vụ Specialty Change của Epic Seven
bản Steam (PC client).

- Chụp màn hình ngầm bằng PrintWindow, click ngầm bằng PostMessage (giống tool Secret Shop).
- Mọi tọa độ tính trên khung chuẩn BASE_W x BASE_H (960x540, shared/base_frame.py) rồi quy đổi theo kích thước cửa sổ
  hiện tại.
- Nguyên tắc an toàn: chỉ bấm khi nhận ra đúng màn hình; gặp màn hình lạ thì dừng (lưu ảnh vào logs/).
  Popup Purchase Energy: chỉ được mua bằng Leif (khi người dùng bật), không bao giờ bấm lựa chọn Skystone.
"""
from __future__ import annotations

import collections
import csv
import glob
import ctypes
import json
import os
import random
import shutil
import sys
import threading
import time
from dataclasses import asdict, dataclass
from datetime import datetime

import cv2
import numpy as np
import win32api

from i18n import t      # i18n.py tự thêm shared/ vào sys.path
from adb_game import restore_emulator
import steam_window
# dùng ở đây và để app.py, build_assets.py, tests nhập từ rbsc như trước
from steam_window import BASE_H, BASE_W, CONNECTION_TAP, MIN_SHARP_W, imread, imwrite, keep_awake  # noqa: F401

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get('ARKYSUITE_DATA') or ROOT         # bản .exe của Arkysuite: %LOCALAPPDATA%\Arkysuite\auto-repeat-battle
ASSETS = os.path.join(ROOT, 'assets')
LOGS = os.path.join(DATA, 'logs')
CALIB = os.path.join(DATA, 'calib')
SETTINGS = os.path.join(DATA, 'settings.json')

# ---------------------------------------------------------------- Bố cục (khung chuẩn BASE_W x BASE_H = 960x540)
# Đo lại 13/12 trên ảnh chụp gốc 960x540 (calib/native_20261212, Steam 12/12); vùng tìm = vùng cũ (khung 966x543) quy
# đổi, nới ra ngoài 1 px khi làm tròn; mép khung là BASE_W / BASE_H.
READY_TITLE_REGION = (0, 0, 140, 60)
START_REGION = (775, 462, 920, 528)
START_BTN = (845, 495)
# bàn có ô chọn độ khó (Hard, 26/11) đẩy supporter + công tắc AUTO xuống ~26 px -> vùng tìm cao hơn
AUTO_REGION = (516, 382, 686, 463)
NO_SUPPORTER_REGION = (516, 298, 686, 468)   # ô Supporter trống ở chỗ supporter + công tắc AUTO
# Popup Purchase Energy (đo trên ảnh gốc 960x540 12/12)
PE_SUBTITLE_REGION = (258, 154, 706, 214)  # dòng chữ chung của popup Purchase / Insufficient Energy
PE_BUTTONS_REGION = (298, 377, 666, 448)
PE_LEIF_REGION = (278, 223, 378, 314)      # icon Leif phải nằm trong ô lựa chọn trái
PE_STONE_REGION = (491, 223, 592, 314)     # icon Skystone phải nằm trong ô lựa chọn phải
PE_LEIF_BOX = (286, 231, 458, 327)         # viền ô lựa chọn Leif (trái, trên, phải, dưới); ô Skystone lệch +215
PE_STONE_DX = 215
PE_LEIF_OPTION = (373, 273)                # bấm vào ô Leif để chọn
PE_CANCEL = (400, 413)
PE_BUY = (560, 413)
# Sau trận (đo trên bản ghi 25/11): CLEAR (chạm để qua) -> MVP (Confirm) -> Try again -> Select Supporter
# (Select Team) -> Ready (Start)
CLEAR_REGION = (362, 293, 607, 378)
CLEAR_TOP_REGION = (362, 169, 607, 264)     # bàn không có Stage Mission: chữ CLEAR nhỏ hơn, nằm cao hơn (26/11)
CLEAR_TAP = (696, 249)                     # chạm vào vùng trống trên màn CLEAR
RESULT_CONFIRM_REGION = (785, 452, BASE_W, BASE_H)
RESULT_DETAILS_REGION = (670, 452, 835, BASE_H)
RESULT_CONFIRM = (875, 494)
TRY_AGAIN_REGION = (824, 462, BASE_W, 533)
LEAVE_LOBBY_REGION = (0, 452, 289, BASE_H)
LEAVE_BTN = (81, 495)
TRY_AGAIN = (884, 495)
SUPPORTER_TITLE_REGION = (139, 39, 378, 115)
SELECT_TEAM_REGION = (730, 462, 895, BASE_H)
SELECT_TEAM = (810, 498)
SUPPORTER_LOADING_REGION = (298, 318, 567, 398)
# Màn thông tin bàn đánh (chọn bàn trong Episode): nút Ready -> Select Supporter -> màn xếp đội (đo 25/11)
STAGE_READY_REGION = (765, 457, BASE_W, BASE_H)
STAGE_ICONS_REGION = (586, 452, 766, BASE_H)
STAGE_READY = (843, 497)
# Chế độ Cốt truyện (đo 11/12 trên Episode 2/3/4): bàn đang chọn luôn ở tâm (41, 174), bàn kế tiếp ngay dưới ở (41, 249).
# So vùng tên bàn đang chọn (STAGE_TITLE_REGION) trước và sau khi bấm: cùng bàn lệch ~2.7, khác bàn lệch >21.
NEXT_STAGE_BTN = (41, 249)
NEXT_STAGE_SPREAD = (12, 12)
STAGE_TITLE_REGION = (66, 154, 243, 197)
STAGE_CHANGED_DIFF = 8.0
# Màn xếp đội ở chế độ Quick Battling (25/11): bấm nút sấm sét (907-949 x 474-518 trên ảnh gốc 960x540) để tắt, về lại
# nút Start. Không bao giờ bấm nút "Quick Battling" bên trái nó (mép phải x 899). Nút sấm sét nhỏ: lệch ngẫu nhiên chỉ ±8.
QUICK_REGION = (775, 452, BASE_W, BASE_H)
QUICK_TOGGLE = (926, 497)
QUICK_SPREAD = (8, 8)
# Popup "Friend" sau trận có supporter (25/11): mời kết bạn -> luôn bấm Cancel (nút 326-474 x 372-418 trên ảnh gốc
# 960x540; Send bắt đầu từ x 487)
FRIEND_TITLE_REGION = (397, 94, 567, 170)
FRIEND_TEXT_REGION = (298, 159, 666, 234)
FRIEND_BUTTONS_REGION = (288, 353, 676, 443)
FRIEND_CANCEL = (400, 396)
# Popup báo tin có dòng "Tap to close." (tăng cấp thân thiết, ...): vị trí có thể khác nhau tuỳ popup -> tìm rộng
TAP_CLOSE_REGION = (248, 119, 716, 528)
# Cảnh truyện giữa lúc auto (26/11): bấm "Skip >" góc trên phải, rồi Confirm ở popup "Are you sure you want to skip the
# story?" (Cancel 325-474 / Confirm 487-635 x 322-367 trên ảnh gốc 960x540). Nút Skip nhỏ: lệch ngẫu nhiên tối đa ±8 / ±6.
# Nhận diện chính nút "Skip >" (chữ trắng) ở góc trên phải rồi bấm vào đúng chỗ tìm thấy (người dùng 26/11: dựa vào nút
# Skip, không dựa vào cảnh truyện). Vùng tìm rộng cả góc phải để nút lệch chỗ vẫn thấy.
SKIP_CORNER_REGION = (636, 0, BASE_W, 90)
STORY_SPREAD = (8, 6)
SKIP_TEXT_REGION = (308, 208, 656, 279)
SKIP_BUTTONS_REGION = (298, 303, 666, 388)
SKIP_CONFIRM = (560, 345)
# Game mất kết nối (giống Secret Shop, ảnh 15/11): dải xanh "There was a connection error..." -> chạm vào dải
# (CONNECTION_TAP) để game kết nối lại. Phép nhận dải và các CONN_* nằm ở shared/steam_window.py.
CONNECTION_RETAP = 3.0                   # dải vẫn còn thì chạm lại sau ngần ấy giây
CONNECTION_WAIT = 120.0                  # mất kết nối liên tục quá ngần ấy giây (không về được màn nào) -> dừng

SCREEN_THRESHOLD = 0.75
ICON_THRESHOLD = 0.80
COVERED_BRIGHT = 0.7       # màn Ready bị popup phủ tối: độ sáng mẫu "Ready" < 70% bình thường
BORDER_ON = 140            # viền vàng nhạt của ô đang chọn: min(G, R) ~200-230; ô không chọn ~25-80
SERVER_TIMEOUT = 12.0
ACTION_TIMEOUT = 8.0       # chờ popup đóng sau khi chạm "Tap to close."
# Tối ưu 25/11 (trước: chờ cố định ~10 giây mỗi trận). Sau khi bấm nút: màn kế tiếp đã nhận ra thì đi tiếp ngay; chỉ
# khi sang màn lạ (đang vào trận, chuyển cảnh) mới cần màn cũ biến mất liên tục GONE_HOLD giây. Bấm mà màn không đổi
# sau ACT_RETRY giây thì bấm lại (chỉ khi vẫn đúng màn đó), tối đa ACT_ATTEMPTS lần.
ACT_RETRY = 2.5
ACT_ATTEMPTS = 3
# Đo trên game thật 26/11 (6 trận, tính từ lúc tool nhận ra màn): Confirm màn MVP bấm lúc 0.5-0.74 s bị game bỏ qua
# (4/4), lúc 0.9 s trở đi được nhận (2/2; trước đó bấm ~1.2 s: 42/42). SETTLE 0.8 -> bấm ~1.0 s.
# Đo lại 11/12 (trace): stage/try_again/supporter/ready đều nhận cú bấm ngay và chuyển màn sau 0.18-0.45 s
# -> hạ SETTLE_DEFAULT xuống 0.10 s và ACT_RETRY các màn phản hồi nhanh xuống 1.5 s.
SETTLE = {'result': 0.8}   # chờ ngần ấy giây sau khi màn hiện rồi mới bấm nút (màn MVP có hiệu ứng mở đầu)
# Confirm được nhận thì màn MVP biến mất sau ~0.28 s -> bị bỏ qua thì bấm lại sau 1.2 s; các màn chuyển nhanh: 1.5 s
ACT_RETRY_STATE = {'result': 1.2, 'stage': 1.5, 'try_again': 1.5, 'supporter': 1.5}
SETTLE_DEFAULT = 0.10
GONE_HOLD = 1.5            # rời sang màn lạ: màn cũ phải biến mất liên tục ngần ấy giây (hiệu ứng chạm che nút)
# màn CLEAR: chạm lần đầu sau ngần ấy giây. Đo 26/11: chạm lúc 0.49 / 0.63 / 0.89 s đều được nhận (6/6); 0.35 -> ~0.5 s
CLEAR_FIRST = 0.35
CLEAR_DELAY = 1.5          # ... chưa qua màn thì chạm lại sau mỗi ngần ấy giây
LOOP_SLEEP = 0.1           # nghỉ giữa hai lần xem màn hình khi không có thao tác
BATTLE_SLEEP = 0.15        # đang đánh: xem màn hình mỗi 0.15 s để thấy CLEAR / Skip sớm hơn mà vẫn nhẹ máy
CLEAR_TAPS = 8
POPUP_TAPS = 8             # popup "Tap to close." nối tiếp nhau: đóng tối đa ngần ấy cái liền
UNKNOWN_LIMIT = 60.0      # ngoài lúc đang đánh: không nhận ra màn nào quá ngần ấy giây (kể cả màn có chuyển động) -> dừng
STATIC_LIMIT = 30.0        # màn hình lạ đứng yên quá ngần ấy giây (thua trận, popup lạ...) -> dừng
STILL_DIFF = 2.0           # chênh lệch trung bình (ảnh xám thu nhỏ) dưới mức này = đứng yên
# màn Ready bị phủ tối mà không phải popup đã biết quá ngần ấy giây -> dừng. Trước 4 s; nâng lên 12 s vì vòng xoay chờ
# server cũng phủ tối màn Ready ~8 s trước khi game báo mất kết nối.
UNKNOWN_POPUP_WAIT = 12.0
MIN_CONTENT_W = 720
POINTER_STILL = 1.0
POINTER_TIMEOUT = 10.0
ENERGY_PER_LEIF = 80
# MIN_SHARP_W (960, steam_window): cửa sổ game hẹp hơn mức này hoặc không đúng 16:9 thì tự đổi cỡ khi bắt đầu chạy
WINDOW_SIZES = [(960, 540), (1024, 576), (1280, 720), (1600, 900), (1920, 1080)]
DEFAULT_SIZE = (1280, 720)
# "Nhịp click ngẫu nhiên": thời gian chờ trước mỗi click thành ngẫu nhiên trong [chờ, chờ + TAP_JITTER] (chờ ổn định
# của màn, ít nhất TAP_DELAY[0]) thay vì cộng thêm 0.1-0.2 giây vào mọi lần chờ; giữ chuột lâu / nhanh hơn một chút
TAP_DELAY = (0.10, 0.20)
TAP_JITTER = 0.15
TAP_HOLD = (0.10, 0.20)
# "Vị trí click ngẫu nhiên": lệch tối đa (x, y) trên khung chuẩn. Đo lại 13/12 trên ảnh gốc 960x540: nút hẹp nhất là
# Leave (~122 px) và Confirm kết quả (~126 px), mọi nút cao >= 45; ô Leif 172 x 96 và cách ô Skystone 43 -> ±40 / ±10
# vẫn nằm trong nút nhưng sát mép: còn ~13 px ngang (mép phải Start khi tắt Quick Battle, Try again), >= 11 px dọc.
# tests/test_multiscale.py kiểm cả 4 góc ô bấm trên mọi cỡ gốc.
TAP_OFFSET = (40, 10)
HISTORY = os.path.join(LOGS, 'history.csv')
# Chẩn đoán (giống Secret Shop): luôn giữ ~15 giây khung hình gần nhất trong bộ nhớ (30 khung, mỗi 0.5 s, JPEG) và lưu
# ra logs/diag/run_*/ khi tool dừng vì lỗi; chỉ giữ ảnh của DIAG_KEEP_RUNS lần lỗi gần nhất.
RECENT_FRAMES, RECENT_EVERY = 30, 0.5
DIAG = os.path.join(LOGS, 'diag')
DIAG_KEEP_RUNS = 5
HISTORY_FIELDS = ['started', 'minutes', 'battles', 'target', 'leif', 'outcome', 'result', 'mode']

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass


class BotError(Exception):
    """Lỗi khiến bot phải dừng (màn hình lạ, thao tác không có tác dụng...)."""


class StopRequested(Exception):
    """Người dùng bấm Dừng (không phải lỗi)."""


class Finished(Exception):
    """Dừng bình thường (hết Energy, đạt giới hạn Leif...)."""


def to_base(img):
    """Thu ảnh về khung chuẩn như khi bot chụp (INTER_AREA; ảnh rộng hơn 16:9 giữ tỉ lệ, cao BASE_H). Đúng cỡ thì giữ nguyên."""
    h, w = img.shape[:2]
    size = (round(w * BASE_H / h), BASE_H) if w / h > BASE_W / BASE_H + 0.01 else (BASE_W, BASE_H)
    return img if (w, h) == size else cv2.resize(img, size, interpolation=cv2.INTER_AREA)


def load_frame(path):
    """Ảnh hiệu chỉnh (ảnh gốc nhiều cỡ, hoặc ảnh cũ đã lưu ở khung 966x543) thu về khung chuẩn; None nếu không đọc được."""
    img = imread(path)
    return None if img is None else to_base(img)


# ================================================================== Cửa sổ game
class GameWindow(steam_window.GameWindow):
    """Cửa sổ game bản Steam (shared/steam_window.py); lỗi báo bằng BotError theo ngôn ngữ của tool."""
    NO_RECT_ERROR = 'err_no_rect'

    def error(self, key):
        return BotError(t(key))


# ================================================================== Nhận diện màn hình
@dataclass
class EnergyPopup:
    leif_icon: float        # độ khớp icon Leif trong ô trái
    stone_icon: float       # độ khớp icon Skystone trong ô phải
    leif_border: float      # độ sáng viền ô trái (ô đang chọn có viền vàng nhạt)
    stone_border: float

    @property
    def layout_ok(self):
        return self.leif_icon >= ICON_THRESHOLD and self.stone_icon >= ICON_THRESHOLD

    @property
    def leif_selected(self):
        """Chắc chắn đang chọn Leif: đúng bố cục, ô Leif có viền sáng, ô Skystone không."""
        return self.layout_ok and self.leif_border >= BORDER_ON and self.stone_border < BORDER_ON


class Vision:
    NAMES = ('ready_title', 'start_btn', 'start_quest_btn', 'auto_on', 'no_supporter', 'pe_subtitle', 'pe_leif', 'pe_stone', 'pe_buttons',
             'clear_text', 'clear_text_top', 'result_confirm', 'result_details', 'try_again', 'leave_lobby', 'supporter_title',
             'select_team', 'tap_close', 'stage_ready', 'stage_icons', 'supporter_loading',
             'quick_btn', 'quick_toggle_on', 'friend_title', 'friend_text', 'friend_buttons',
             'skip_btn', 'skip_text', 'skip_buttons')

    def __init__(self):
        self.t = {}
        for name in self.NAMES:
            img = imread(os.path.join(ASSETS, f'{name}.png'))
            if img is None:
                raise FileNotFoundError(t('err_assets_missing', name=name))
            self.t[name] = img

    @staticmethod
    def best(img, tmpl, region):
        x0, y0, x1, y1 = region
        res = cv2.matchTemplate(img[y0:y1, x0:x1], tmpl, cv2.TM_CCOEFF_NORMED)
        _, mx, _, loc = cv2.minMaxLoc(res)
        return float(mx), (loc[0] + x0, loc[1] + y0)

    def _locate(self, img, name, region):
        """(độ khớp, độ sáng so với ảnh mẫu, (x, y, rộng, cao) chỗ khớp nhất) - popup phủ tối màn hình nhưng hình dạng
        vẫn khớp."""
        tmpl = self.t[name]
        score, (x, y) = self.best(img, tmpl, region)
        th, tw = tmpl.shape[:2]
        return score, img[y:y + th, x:x + tw].mean() / max(1.0, tmpl.mean()), (x, y, tw, th)

    def _mark(self, img, name, region):
        """(độ khớp, độ sáng so với ảnh mẫu)."""
        return self._locate(img, name, region)[:2]

    def ready_state(self, img):
        """'ready': màn Ready không bị che; 'covered': màn Ready bị popup / vòng chờ phủ tối; None: màn khác."""
        s1, b1 = self._mark(img, 'ready_title', READY_TITLE_REGION)
        if s1 < SCREEN_THRESHOLD:
            return None
        s2, b2 = self._mark(img, 'start_btn', START_REGION)
        if s2 < SCREEN_THRESHOLD:
            s2, b2 = self._mark(img, 'start_quest_btn', START_REGION)
        if s2 < SCREEN_THRESHOLD:
            return None
        return 'ready' if min(b1, b2) > COVERED_BRIGHT else 'covered'

    def _bright_match(self, img, name, region):
        score, bright = self._mark(img, name, region)
        return score >= SCREEN_THRESHOLD and bright > COVERED_BRIGHT

    # Dải xanh "There was a connection error. Please try to connect again." của game, nửa dưới dải trống (dùng chung
    # với Secret Shop: shared/steam_window.py)
    is_connection_error = staticmethod(steam_window.connection_error)

    def screen(self, img):
        """Tên màn hình đang hiện: 'connection' (game báo mất kết nối), 'energy_popup', 'ready', 'covered' (màn Ready
        bị phủ tối), 'supporter', 'clear', 'result' (màn MVP), 'try_again', hoặc None (đang đánh / chuyển cảnh / màn
        lạ)."""
        if self.is_connection_error(img):
            return 'connection'
        if self.is_energy_popup(img):
            return 'energy_popup'
        if self.best(img, self.t['skip_text'], SKIP_TEXT_REGION)[0] >= SCREEN_THRESHOLD and \
                self.best(img, self.t['skip_buttons'], SKIP_BUTTONS_REGION)[0] >= SCREEN_THRESHOLD:
            return 'story_skip'
        if self.skip_point(img):
            return 'skip'
        if all(self.best(img, self.t[name], region)[0] >= SCREEN_THRESHOLD for name, region in (
                ('friend_title', FRIEND_TITLE_REGION), ('friend_text', FRIEND_TEXT_REGION),
                ('friend_buttons', FRIEND_BUTTONS_REGION))):
            return 'friend'
        if self.tap_close_point(img):
            return 'tap_close'
        if self._bright_match(img, 'quick_btn', QUICK_REGION) and \
                self._bright_match(img, 'quick_toggle_on', QUICK_REGION):
            return 'quick'
        state = self.ready_state(img)
        if state:
            return state
        if self._bright_match(img, 'select_team', SELECT_TEAM_REGION) and \
                self._bright_match(img, 'supporter_title', SUPPORTER_TITLE_REGION):
            # đang tải danh sách supporter: chưa bấm Select Team (coi như đang chuyển cảnh)
            if self.best(img, self.t['supporter_loading'], SUPPORTER_LOADING_REGION)[0] >= SCREEN_THRESHOLD:
                return None
            return 'supporter'
        # độ sáng chỉ xét ở nút Ready (popup phủ tối cả nút); 2 nút tròn nằm trên ảnh nền của bàn, nền tối (Episode 3,
        # 26/11) làm chúng tối hơn mẫu dù không có popup
        if self._bright_match(img, 'stage_ready', STAGE_READY_REGION) and \
                self.best(img, self.t['stage_icons'], STAGE_ICONS_REGION)[0] >= SCREEN_THRESHOLD:
            return 'stage'
        if self._bright_match(img, 'result_confirm', RESULT_CONFIRM_REGION) and \
                self._bright_match(img, 'result_details', RESULT_DETAILS_REGION):
            return 'result'
        if self._bright_match(img, 'try_again', TRY_AGAIN_REGION) and \
                self._bright_match(img, 'leave_lobby', LEAVE_LOBBY_REGION):
            return 'try_again'
        if self.best(img, self.t['clear_text'], CLEAR_REGION)[0] >= SCREEN_THRESHOLD or \
                self.best(img, self.t['clear_text_top'], CLEAR_TOP_REGION)[0] >= SCREEN_THRESHOLD:
            return 'clear'
        return None

    def is_screen(self, img, state):
        """Kiểm nhanh ngay trước khi bấm: chỉ so đúng mẫu của màn `state` (~1-2 ms thay vì quét cả ~28 mẫu), nhưng vẫn
        chặn ngay nếu dải mất kết nối hoặc popup mua Energy vừa bật đè lên."""
        if state != 'connection' and self.is_connection_error(img):
            return False
        if state != 'energy_popup' and self.is_energy_popup(img):
            return False
        if state == 'ready':
            return self.ready_state(img) == 'ready'
        if state == 'result':
            return (self._bright_match(img, 'result_confirm', RESULT_CONFIRM_REGION)
                    and self._bright_match(img, 'result_details', RESULT_DETAILS_REGION))
        if state == 'try_again':
            return (self._bright_match(img, 'try_again', TRY_AGAIN_REGION)
                    and self._bright_match(img, 'leave_lobby', LEAVE_LOBBY_REGION))
        if state == 'supporter':
            return (self._bright_match(img, 'select_team', SELECT_TEAM_REGION)
                    and self._bright_match(img, 'supporter_title', SUPPORTER_TITLE_REGION)
                    and self.best(img, self.t['supporter_loading'], SUPPORTER_LOADING_REGION)[0] < SCREEN_THRESHOLD)
        if state == 'stage':
            return (self._bright_match(img, 'stage_ready', STAGE_READY_REGION)
                    and self.best(img, self.t['stage_icons'], STAGE_ICONS_REGION)[0] >= SCREEN_THRESHOLD)
        if state == 'quick':
            return (self._bright_match(img, 'quick_btn', QUICK_REGION)
                    and self._bright_match(img, 'quick_toggle_on', QUICK_REGION))
        if state == 'friend':
            return all(self.best(img, self.t[n], r)[0] >= SCREEN_THRESHOLD for n, r in (
                ('friend_title', FRIEND_TITLE_REGION), ('friend_text', FRIEND_TEXT_REGION),
                ('friend_buttons', FRIEND_BUTTONS_REGION)))
        if state == 'skip':
            return self.skip_point(img) is not None
        if state == 'story_skip':
            return (self.best(img, self.t['skip_text'], SKIP_TEXT_REGION)[0] >= SCREEN_THRESHOLD
                    and self.best(img, self.t['skip_buttons'], SKIP_BUTTONS_REGION)[0] >= SCREEN_THRESHOLD)
        if state == 'tap_close':
            return self.tap_close_point(img) is not None
        if state == 'clear':
            return (self.best(img, self.t['clear_text'], CLEAR_REGION)[0] >= SCREEN_THRESHOLD
                    or self.best(img, self.t['clear_text_top'], CLEAR_TOP_REGION)[0] >= SCREEN_THRESHOLD)
        return self.screen(img) == state

    def skip_point(self, img):
        '''Tâm nút "Skip >" ở góc trên phải nếu đang hiện (sáng: popup phủ lên làm tối nút), ngược lại None.'''
        score, bright, (x, y, tw, th) = self._locate(img, 'skip_btn', SKIP_CORNER_REGION)
        if score < SCREEN_THRESHOLD or bright <= COVERED_BRIGHT:
            return None
        return x + tw // 2, y + th // 2

    def tap_close_point(self, img):
        """Tâm dòng "Tap to close." nếu đang có popup báo tin, ngược lại None."""
        score, (x, y) = self.best(img, self.t['tap_close'], TAP_CLOSE_REGION)
        if score < SCREEN_THRESHOLD:
            return None
        th, tw = self.t['tap_close'].shape[:2]
        return x + tw // 2, y + th // 3          # giữa dòng chữ (mũi tên nằm ở phần dưới ảnh mẫu)

    def auto_on(self, img):
        return self._bright_match(img, 'auto_on', AUTO_REGION)

    def no_supporter(self, img):
        """Màn Ready chưa chọn supporter: ô Supporter trống, không có công tắc AUTO để kiểm tra."""
        return self._bright_match(img, 'no_supporter', NO_SUPPORTER_REGION)

    def auto_check(self, img):
        """'on': công tắc AUTO đang bật; 'no_supporter': không có công tắc để xem; 'off': có công tắc mà đang tắt."""
        if self.auto_on(img):
            return 'on'
        return 'no_supporter' if self.no_supporter(img) else 'off'

    def is_energy_popup(self, img):
        return (self.best(img, self.t['pe_subtitle'], PE_SUBTITLE_REGION)[0] >= SCREEN_THRESHOLD
                and self.best(img, self.t['pe_buttons'], PE_BUTTONS_REGION)[0] >= SCREEN_THRESHOLD)

    @staticmethod
    def border(img, box):
        """Độ sáng viền của một ô lựa chọn: mỗi cạnh lấy đường sáng nhất trong ±6px quanh vị trí đo, rồi lấy điểm tối
        nhất (bách phân vị 10) dọc cạnh - viền phải chạy liền; trả về cạnh tối nhất trong 4 cạnh."""
        x0, y0, x1, y1 = box
        m = np.minimum(img[..., 1], img[..., 2]).astype(np.float32)     # vàng nhạt / trắng: cả G và R đều sáng
        pad, inset = 6, 15                                              # bỏ góc bo tròn
        edges = (m[y0 - pad:y0 + pad, x0 + inset:x1 - inset].max(axis=0),
                 m[y1 - pad:y1 + pad, x0 + inset:x1 - inset].max(axis=0),
                 m[y0 + inset:y1 - inset, x0 - pad:x0 + pad].max(axis=1),
                 m[y0 + inset:y1 - inset, x1 - pad:x1 + pad].max(axis=1))
        return float(min(np.percentile(e, 10) for e in edges))

    def energy_popup(self, img):
        x0, y0, x1, y1 = PE_LEIF_BOX
        return EnergyPopup(
            leif_icon=self.best(img, self.t['pe_leif'], PE_LEIF_REGION)[0],
            stone_icon=self.best(img, self.t['pe_stone'], PE_STONE_REGION)[0],
            leif_border=self.border(img, PE_LEIF_BOX),
            stone_border=self.border(img, (x0 + PE_STONE_DX, y0, x1 + PE_STONE_DX, y1)),
        )


# ================================================================== Cài đặt
@dataclass
class Settings:
    runs: int = 10                       # số trận cần đánh (hoặc số bàn ở chế độ Cốt truyện)
    mode: str = 'repeat'                 # 'repeat': lặp một bàn; 'story': tự sang bàn kế tiếp trong chương
    buy_energy_with_leif: bool = False   # hết Energy thì mua bằng Leif (1 Leif = 80 Energy)
    max_leif: int = 0                    # số Leif tối đa được dùng trong một lần chạy (0 = không giới hạn)
    battle_timeout_min: float = 10.0     # một trận lâu hơn ngần ấy phút thì dừng
    max_minutes: float = 0               # chạy quá ngần ấy phút thì dừng trước trận kế tiếp (0 = không giới hạn)
    stop_hotkey: str = 'f8'
    theme: str = 'light'                 # màu nền giao diện: 'light' / 'dark'
    window_size: tuple = DEFAULT_SIZE    # cỡ cửa sổ game chọn trong ô Size (một trong WINDOW_SIZES)
    pin_game: bool = False               # ghim cửa sổ game lên trên cùng
    tap_delay: bool = False              # nhịp click ngẫu nhiên
    tap_offset: bool = False             # vị trí click ngẫu nhiên
    auto_restore: bool = False           # game bị thu nhỏ: tự mở lại (tắt: chờ người dùng mở lại)
    sound: bool = True                   # âm báo khi chạy xong và khi đang chờ người dùng
    tracker: bool = True                 # thu nhỏ thành thanh theo dõi khi chạy
    app_pos: list = None                 # vị trí cửa sổ tool lần trước
    tracker_pos: list = None             # vị trí thanh theo dõi lần trước
    language: str = 'en'                 # ngôn ngữ giao diện + nhật ký: 'en' (mặc định) / 'vi'
    source: str = ''                     # 'steam' / 'emulator' (trống: tự dò lần đầu)
    adb_serial: str = ''                 # địa chỉ ADB tự nhập cho giả lập (trống: tự dò)
    emulator_choice: list = None         # [tên giả lập, serial] người dùng chọn trong ô Chọn giả lập

    @classmethod
    def load(cls):
        try:
            with open(SETTINGS, encoding='utf-8') as f:
                data = json.load(f)
        except (OSError, ValueError):
            return cls()
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**known)

    def save(self):
        os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
        with open(SETTINGS, 'w', encoding='utf-8') as f:
            json.dump(asdict(self), f, indent=2)


# ================================================================== Bot
def small_gray(img):
    """Ảnh xám thu nhỏ 240x135 (int16) để so hai khung hình: màn hình đứng yên / đã đổi."""
    return cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (240, 135), interpolation=cv2.INTER_AREA).astype(np.int16)


def stage_title_gray(img):
    """Vùng tên bàn đang chọn ở cột trái màn thông tin bàn (Episode) để biết đã chuyển sang bàn mới chưa."""
    x0, y0, x1, y1 = STAGE_TITLE_REGION
    return cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY).astype(np.int16)


class RepeatBot:
    def __init__(self, window: GameWindow, settings: Settings, on_log=None, on_update=None, vision=None):
        self.win = window
        self.adb = getattr(window, 'via_adb', False)
        self.cfg = settings
        self.vision = vision or Vision()
        self.on_log = on_log or (lambda msg, level: print(msg))
        self.on_update = on_update or (lambda bot: None)
        self._stop = threading.Event()
        self.thread = None
        self.runs_done = 0
        self.leif_used = 0
        self.result = None          # lý do dừng
        self.outcome = None         # 'done' / 'stopped' / 'failed' khi đã dừng
        self._cursor = None
        self._cursor_moved = 0.0
        self._screen_at = 0.0       # mốc giờ màn hiện tại xuất hiện (đo tốc độ trong trace)
        self._pause = threading.Event()
        self.paused = False         # đang tạm dừng thật (đã tới điểm an toàn)
        self.paused_secs = 0.0      # tổng thời gian tạm dừng (không tính vào thời gian chạy / giới hạn phút)
        self.pause_start = None
        self.waiting = False        # đang chờ cửa sổ game được mở lại (bị thu nhỏ)
        self._shift = 0.0           # thời gian chờ chưa bù vào các mốc giờ của vòng lặp
        self.started = None
        self._recent = collections.deque(maxlen=RECENT_FRAMES)     # (thời điểm, ảnh JPEG) ~15 giây gần nhất
        self._recent_at = 0.0
        os.makedirs(LOGS, exist_ok=True)
        # Mỗi lần chạy một file log (đóng cửa sổ tool vẫn còn để xem lại)
        self.run_id = f'{datetime.now():%Y%m%d_%H%M%S}'
        self.logfile = os.path.join(LOGS, f'run_{self.run_id}.log')

    # --- tiện ích
    def log(self, msg, level='info'):
        line = f'{datetime.now():%H:%M:%S} {msg}'
        try:
            with open(self.logfile, 'a', encoding='utf-8') as f:
                f.write(line + ('' if level == 'info' else f'  [{level}]') + '\n')
        except OSError:
            pass
        self.on_log(line, level)

    def stop(self):
        self._stop.set()

    @property
    def stopping(self):
        return self._stop.is_set()

    def request_pause(self):
        """Tạm dừng ở điểm an toàn kế tiếp: giữa hai trận, ngay trước khi bấm nút (không bao giờ giữa trận)."""
        if not self._pause.is_set():
            self._pause.set()
            self.log(t('log_pause_requested'))

    def resume(self):
        self._pause.clear()

    @property
    def pause_requested(self):
        return self._pause.is_set()

    def elapsed(self):
        """Thời gian đã chạy (giây), không tính lúc tạm dừng."""
        if self.started is None:
            return 0.0
        now = time.time()
        paused = self.paused_secs + (now - self.pause_start if self.pause_start else 0.0)
        return now - self.started.timestamp() - paused

    def pause_point(self):
        """Người dùng đã bấm Tạm dừng: chờ tới khi bấm Chạy tiếp (hoặc Dừng). Trả về True nếu đã tạm dừng."""
        if not self._pause.is_set() or self.stopping:
            return False
        self.paused, self.pause_start = True, time.time()
        self.log(t('log_paused'), 'warn')
        self.on_update(self)
        try:
            while self._pause.is_set():
                self.check_stop()
                time.sleep(0.1)
        finally:
            self.paused_secs += time.time() - self.pause_start
            self.paused, self.pause_start = False, None
            self.on_update(self)
        self.log(t('log_resumed'))
        return True

    def _remember(self, img):
        now = time.time()
        if now - self._recent_at >= RECENT_EVERY:
            ok, buf = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 85])
            if ok:
                self._recent.append((now, buf))
            self._recent_at = now

    def dump_recent(self):
        """Dừng vì lỗi: lưu ~15 giây khung hình ngay trước đó vào logs/diag/run_*/. Trả về thư mục (None nếu không
        có ảnh)."""
        frames = list(self._recent)
        if not frames:
            return None
        folder = os.path.join(DIAG, f'run_{self.run_id}')
        try:
            os.makedirs(folder, exist_ok=True)
            last = frames[-1][0]
            for i, (ts, buf) in enumerate(frames, 1):
                buf.tofile(os.path.join(folder, f'{i:02d}_{datetime.fromtimestamp(ts):%H%M%S}_{ts - last:+.1f}s.jpg'))
            for old in sorted(glob.glob(os.path.join(DIAG, 'run_*')))[:-DIAG_KEEP_RUNS]:
                shutil.rmtree(old, ignore_errors=True)
        except OSError:
            return None
        return folder

    def check_stop(self):
        if self.stopping:
            raise StopRequested()

    def save_debug(self, img, tag):
        path = os.path.join(LOGS, f'{datetime.now():%Y%m%d_%H%M%S}_{tag}.png')
        if img is not None:
            imwrite(path, img)
        return path

    def wait_restored(self):
        """Cửa sổ game bị thu nhỏ: chờ tới khi được mở lại (không giới hạn, F8 / Dừng vẫn dừng được). Thời gian chờ
        tính như tạm dừng: không vào thời gian chạy, giới hạn phút, giới hạn một trận."""
        self.waiting, self.pause_start = True, time.time()
        self.log(t('log_wait_minimized'), 'warn')
        self.on_update(self)
        try:
            while self.win.alive() and self.win.minimized():
                self.check_stop()
                time.sleep(0.2)
        finally:
            waited = time.time() - self.pause_start
            self.paused_secs += waited
            self._shift += waited
            self.waiting, self.pause_start = False, None
            self.on_update(self)
        self.log(t('log_restored'))
        self._stop.wait(1.0)            # game vẽ lại khung hình sau khi được mở lại

    def grab(self, timeout=15.0):
        deadline = time.time() + timeout
        while True:
            self.check_stop()
            if not self.win.alive():
                raise BotError(t('err_game_closed'))
            if self.win.minimized():
                if self.cfg.auto_restore:       # công tắc "Tự mở lại game khi bị thu nhỏ": mở lại, không chiếm focus
                    if self.adb:
                        restore_emulator(self.win, lambda: self.log(t('log_auto_restored'), 'warn'))
                    else:
                        self.win.restore_no_focus()
                        self._stop.wait(1.0)    # game vẽ lại khung hình sau khi được mở lại
                        if not self.win.minimized():
                            self.log(t('log_auto_restored'), 'warn')
                if self.win.minimized():        # tắt công tắc / mở lại không được: chờ người dùng mở lại
                    self.wait_restored()
                deadline = time.time() + timeout
                continue
            img = self.win.capture()
            if img is not None:
                if self.win.content_width() < MIN_CONTENT_W:
                    raise BotError(t('err_small', min=MIN_CONTENT_W))
                self._remember(img)
                return img
            if time.time() > deadline:
                raise BotError(t('err_no_capture'))
            time.sleep(0.3)

    def wait_pointer(self):
        """Chuột thật đang di chuyển trên cửa sổ game thì chờ nó đứng yên / rời game (tối đa POINTER_TIMEOUT giây)."""
        if self.adb:
            return
        since = time.time()
        pos = self.win.cursor_on_game()
        if pos != self._cursor:
            self._cursor, self._cursor_moved = pos, time.time()
        while self._cursor is not None and time.time() - self._cursor_moved < POINTER_STILL:
            self.check_stop()
            if time.time() - since > POINTER_TIMEOUT:
                raise BotError(t('err_pointer'))
            time.sleep(0.05 if self.adb else 0.03)
            pos = self.win.cursor_on_game()
            if pos != self._cursor:
                self._cursor, self._cursor_moved = pos, time.time()

    def click(self, point, check, what, strict=True, spread=TAP_OFFSET):
        """Bấm `point` chỉ khi ảnh chụp ngay trước đó vẫn đúng màn hình (`check(ảnh)`). Sai màn hình: dừng
        (strict) hoặc bỏ qua cú bấm và trả về False."""
        self.wait_pointer()
        img = self.grab()
        if not check(img):
            if not strict:
                return False
            raise BotError(t('err_screen_changed', what=what) + t('image', path=self.save_debug(img, 'screen_changed')))
        bx, by = point
        if self.cfg.tap_offset:
            bx += random.uniform(-spread[0], spread[0])
            by += random.uniform(-spread[1], spread[1])
        if self.cfg.tap_delay:
            self.win.click(bx, by, hold=random.uniform(*TAP_HOLD))
        else:
            self.win.click(bx, by)
        self.trace(f'click {what} ({bx:.0f}, {by:.0f})')
        return True

    def pause(self, base):
        """Chờ `base` giây trước một cú bấm; bật nhịp click ngẫu nhiên thì chờ ngẫu nhiên trong
        [max(base, TAP_DELAY[0]), ... + TAP_JITTER]."""
        if self.cfg.tap_delay:
            base = random.uniform(max(base, TAP_DELAY[0]), max(base, TAP_DELAY[0]) + TAP_JITTER)
        self._stop.wait(base)

    def trace(self, msg):
        """Mốc thời gian chi tiết (tới mili giây) chỉ ghi vào file log, để đo và tối ưu thời gian chờ."""
        try:
            with open(self.logfile, 'a', encoding='utf-8') as f:
                f.write(f'{datetime.now():%H:%M:%S.%f}'[:-3] + f' {msg}  [trace]\n')
        except OSError:
            pass

    def wait_for(self, cond, timeout, interval=0.1):
        deadline = time.time() + timeout
        while True:
            img = self.grab()
            if cond(img):
                return img
            if time.time() > deadline:
                return None
            time.sleep(interval)

    def leif_limit_reached(self):
        return self.cfg.max_leif > 0 and self.leif_used >= self.cfg.max_leif

    def leif_text(self):
        return f'{self.leif_used}/{self.cfg.max_leif}' if self.cfg.max_leif > 0 else str(self.leif_used)

    # --- các bước
    def handle_energy_popup(self, img):
        """Popup Purchase Energy (bấm Start khi thiếu Energy). Trả về True nếu đã mua bằng Leif."""
        v = self.vision
        is_popup = v.is_energy_popup
        allowed = self.cfg.buy_energy_with_leif and not self.leif_limit_reached()
        if not allowed:
            self.click(PE_CANCEL, is_popup, 'Cancel')
            self.wait_for(lambda im: not is_popup(im), 5.0)
            raise Finished(t('done_no_energy_limit', used=self.leif_text()) if self.cfg.buy_energy_with_leif
                           else t('done_no_energy_off'))
        info = v.energy_popup(img)
        if not info.layout_ok:
            self.click(PE_CANCEL, is_popup, 'Cancel')
            raise BotError(t('err_popup_layout') + t('image', path=self.save_debug(img, 'energy_popup_layout')))
        if not info.leif_selected:
            self.click(PE_LEIF_OPTION, lambda im: is_popup(im) and v.energy_popup(im).layout_ok, t('what_leif'))
            img = self.wait_for(lambda im: is_popup(im) and v.energy_popup(im).leif_selected, 3.0)
            if img is None:
                self.click(PE_CANCEL, is_popup, 'Cancel')
                raise BotError(t('err_leif_select'))
        # Kiểm tra lại ngay trước khi bấm Buy: popup vẫn mở và đang chọn Leif (không bao giờ mua bằng Skystone)
        self.pause(SETTLE_DEFAULT)
        self.click(PE_BUY, lambda im: is_popup(im) and v.energy_popup(im).leif_selected, 'Buy')
        img = self.wait_for(lambda im: v.screen(im) in ('ready', 'try_again'), SERVER_TIMEOUT)
        if img is None:
            raise BotError(t('err_after_buy') + t('image', path=self.save_debug(self.grab(), 'after_buy')))
        self.leif_used += 1
        self.log(t('log_bought', energy=ENERGY_PER_LEIF, used=self.leif_text()))
        self.on_update(self)
        return True

    def left_state(self, state, timeout, hold=GONE_HOLD):
        """Chờ màn hình rời màn `state`: sang một màn đã biết khác thì xong ngay; sang màn lạ (None) thì màn cũ phải
        biến mất liên tục `hold` giây (hiệu ứng sáng khi chạm che nút một lúc làm màn hình trông như đã đổi, rồi nút
        hiện lại - 25/11 vì thế Start bị bấm 2 lần mỗi trận)."""
        t0 = time.time()
        if self.adb:                            # giả lập: đợi qua khung hình đệm ngay sau cú bấm
            self._stop.wait(0.08)
        deadline = time.time() + timeout
        since = None
        while time.time() < deadline:
            now = self.vision.screen(self.grab())
            if now == state:
                since = None
            elif now is not None:
                self.trace(f'{state} -> {now} (+{time.time() - t0:.2f}s)')
                return True
            else:
                since = since or time.time()
                if time.time() - since >= hold:
                    self.trace(f'{state} -> ? (+{time.time() - t0:.2f}s)')
                    return True
            time.sleep(0.05 if self.adb else 0.03)
        return False

    def act(self, point, state, what, spread=TAP_OFFSET):
        """Bấm nút của màn `state` rồi chờ màn đó biến mất; vẫn còn thì bấm lại 1 lần, rồi dừng."""
        is_state = lambda im: self.vision.is_screen(im, state)
        # Nút vừa hiện có thể chưa nhận cú bấm (25/11: Confirm bấm ngay khi màn MVP hiện thì không có tác dụng)
        self.pause(SETTLE.get(state, SETTLE_DEFAULT))
        for attempt in range(ACT_ATTEMPTS):
            seen_dt = f' (+{time.time() - self._screen_at:.2f}s)' if self._screen_at else ''
            if not self.click(point, is_state, f'{what}{seen_dt}', strict=False, spread=spread):
                return                              # màn hình đã tự đổi: để vòng lặp xem lại
            retry = ACT_RETRY if self.adb else ACT_RETRY_STATE.get(state, ACT_RETRY)
            if self.left_state(state, retry):
                return
            self.trace(f'{state}: no change after {retry} s, retry')
        raise BotError(t('err_stuck', what=what, n=ACT_ATTEMPTS)
                       + t('image', path=self.save_debug(self.grab(), 'stuck')))

    def pass_clear(self):
        """Màn CLEAR: chạm vào vùng trống tới khi qua màn."""
        is_clear = lambda im: self.vision.screen(im) == 'clear'
        for i in range(CLEAR_TAPS):
            if self.wait_for(lambda im: not is_clear(im), CLEAR_FIRST if i == 0 else CLEAR_DELAY) is not None:
                return
            self.pause(0)
            self.click(CLEAR_TAP, is_clear, t('what_clear'), strict=False)
        raise BotError(t('err_clear_stuck') + t('image', path=self.save_debug(self.grab(), 'clear_stuck')))

    def close_popups(self):
        """Popup báo tin "Tap to close." (có thể nhiều cái nối tiếp): chạm vào dòng chữ đó tới khi hết popup."""
        v = self.vision
        is_popup = lambda im: v.screen(im) == 'tap_close'
        for _ in range(POPUP_TAPS):
            self.pause(SETTLE_DEFAULT)
            img = self.grab()
            point = v.tap_close_point(img) if is_popup(img) else None
            if point is None:
                return
            self.log(t('log_popup_closed'))
            if self.click(point, is_popup, 'Tap to close', strict=False):
                self.wait_for(lambda im: not is_popup(im), ACTION_TIMEOUT)
        raise BotError(t('err_popup_stuck') + t('image', path=self.save_debug(self.grab(), 'popup_stuck')))

    def select_next_stage(self, img):
        """Chế độ Cốt truyện: trên màn thông tin bàn (`stage`), bấm vào bàn kế tiếp ngay dưới bàn đang chọn và chờ
        tên bàn đổi. Trả về True nếu đã chuyển sang bàn mới, False nếu không còn bàn mới trong chương."""
        before = stage_title_gray(img)
        is_stage = lambda im: self.vision.is_screen(im, 'stage')
        self.pause(SETTLE_DEFAULT)
        for _ in range(2):
            if not self.click(NEXT_STAGE_BTN, is_stage, 'Next stage', strict=False, spread=NEXT_STAGE_SPREAD):
                return True                     # màn hình đã tự đổi (sang cảnh khác): để vòng lặp xem lại
            changed = self.wait_for(
                lambda im: not is_stage(im) or np.abs(stage_title_gray(im) - before).mean() > STAGE_CHANGED_DIFF,
                2.0)
            if changed is not None:
                self._stop.wait(0.35)           # chờ danh sách cuộn xong về đúng vị trí
                return True
        return False

    def done(self):
        return self.cfg.runs > 0 and self.runs_done >= self.cfg.runs

    def total_text(self):
        return str(self.cfg.runs) if self.cfg.runs > 0 else '∞'

    def time_up(self):
        """Đã chạy quá giới hạn thời gian (không tính lúc tạm dừng; chỉ xét giữa hai trận: trận đang đánh luôn được
        đánh xong)."""
        return self.cfg.max_minutes > 0 and self.elapsed() >= self.cfg.max_minutes * 60

    # --- vòng chạy
    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _loop(self):
        v = self.vision
        img = self.grab()
        first = v.screen(img)
        if first not in ('ready', 'try_again', 'supporter', 'stage', 'quick', 'energy_popup', 'tap_close', 'friend',
                         'result'):
            raise BotError(t('err_not_ready') + t('image', path=self.save_debug(img, 'not_ready')))
        if first == 'ready' and v.auto_check(img) == 'off':
            raise BotError(t('err_auto_off_start'))
        warned_no_supporter = False
        story_mode = self.cfg.mode == 'story'
        need_next = False                       # chế độ Cốt truyện: vừa qua 1 bàn, cần sang bàn kế tiếp ở màn stage
        entered_stage = None                    # vùng tên bàn lúc bấm Ready (nếu game tự sang bàn mới thì khỏi bấm)
        stage_entered = False                   # vừa bấm Ready từ màn stage (nhận diện bàn chỉ có cốt truyện)
        story_skipped = False                   # vừa bấm Confirm bỏ qua cốt truyện sau khi vào từ màn stage
        buy = t('buy_on', max=self.cfg.max_leif or '∞') if self.cfg.buy_energy_with_leif else t('buy_off')
        self.log(t('log_begin_story' if story_mode else 'log_begin', runs=self.total_text(), buy=buy))
        if self.cfg.max_minutes > 0:
            self.log(t('log_time_limit', mins=f'{self.cfg.max_minutes:g}'))
        in_battle, battle_started, clear_seen = False, 0.0, False
        ref, still_since, covered_since = None, time.time(), None
        known_at = time.time()          # lần gần nhất nhận ra một màn đã biết
        conn_since, conn_tapped = None, 0.0     # mất kết nối từ lúc nào / lần chạm dải thông báo gần nhất
        last_screen = 'start'
        while True:
            img = self.grab()
            shift, self._shift = self._shift, 0.0
            if shift:                       # vừa chờ game bị thu nhỏ: dời mọi mốc giờ, không tính lúc chờ
                still_since, known_at, battle_started = still_since + shift, known_at + shift, battle_started + shift
                covered_since = covered_since and covered_since + shift
                conn_since = conn_since and conn_since + shift
                ref = None
            s = v.screen(img)
            if s != last_screen:
                self._screen_at = time.time()
                self.trace(f'screen {s}')
                last_screen = s
            if s is not None:
                known_at = time.time()
            small = small_gray(img)
            if ref is None or np.abs(small - ref).mean() > STILL_DIFF:
                ref, still_since = small, time.time()
            if s != 'covered':
                covered_since = None
            if conn_since and s not in (None, 'covered', 'connection'):
                conn_since = None
                self.log(t('log_reconnected'))
            if s == 'connection':
                if not conn_since:
                    conn_since = time.time()
                    self.log(t('log_connection_lost'), 'warn')
                if time.time() - conn_since > CONNECTION_WAIT:
                    raise BotError(t('err_connection', secs=f'{CONNECTION_WAIT:.0f}')
                                   + t('image', path=self.save_debug(img, 'connection')))
                if time.time() - conn_tapped > CONNECTION_RETAP:
                    self.click(CONNECTION_TAP, v.is_connection_error, t('what_reconnect'), strict=False)
                    conn_tapped = time.time()
            elif s == 'energy_popup':
                self.handle_energy_popup(img)
            elif s == 'tap_close':
                self.close_popups()
            elif s == 'skip':
                self.log(t('log_skip_button'))
                self.act(v.skip_point(img), 'skip', 'Skip', spread=STORY_SPREAD)
            elif s == 'story_skip':
                self.act(SKIP_CONFIRM, 'story_skip', 'Confirm')
                if story_mode and stage_entered and not in_battle:
                    story_skipped = True
            elif s == 'friend':
                self.log(t('log_friend_cancel'))
                self.act(FRIEND_CANCEL, 'friend', 'Cancel')
            elif s in ('ready', 'try_again', 'supporter', 'stage', 'quick'):
                # Màn thua cũng có nút Try again (26/11): trận vừa bấm Start mà kết thúc ở Try again, không qua màn CLEAR
                # -> coi là thua, dừng hẳn (người dùng chọn: thua thì dừng), không bấm Try again
                if s == 'try_again' and in_battle and not clear_seen:
                    raise BotError(t('err_defeat', n=self.runs_done + 1, total=self.total_text())
                                   + t('image', path=self.save_debug(img, 'defeat')))
                if story_mode and s == 'stage' and not need_next and stage_entered and story_skipped:
                    # Bàn chỉ có cốt truyện (không đánh): đã Skip xong và quay lại màn stage -> sang bàn kế tiếp
                    need_next, stage_entered, story_skipped = True, False, False
                if self.done():
                    raise Finished(t('done_story_runs' if story_mode else 'done_runs', runs=self.runs_done))
                if self.time_up():
                    raise Finished(t('done_story_time' if story_mode else 'done_time',
                                     mins=f'{self.cfg.max_minutes:g}', runs=self.runs_done))
                if self.pause_point():          # người dùng có thể đã dùng game: xem lại màn hình từ đầu
                    ref, still_since, known_at = None, time.time(), time.time()
                    continue
                if s == 'ready':
                    auto = v.auto_check(img)
                    if auto == 'off':
                        raise BotError(t('err_auto_off'))
                    if auto == 'no_supporter' and not warned_no_supporter:
                        warned_no_supporter = True
                        self.log(t('warn_no_supporter'), 'warn')
                    self.act(START_BTN, 'ready', 'Start')
                    in_battle, battle_started, clear_seen = True, time.time(), False
                    self.log(t('log_started', n=self.runs_done + 1, total=self.total_text()))
                elif s == 'try_again':
                    if story_mode:
                        self.act(LEAVE_BTN, 'try_again', 'Leave')
                    else:
                        self.act(TRY_AGAIN, 'try_again', 'Try again')
                elif s == 'stage':
                    if story_mode and need_next:
                        if entered_stage is not None and np.abs(stage_title_gray(img) - entered_stage).mean() > STAGE_CHANGED_DIFF:
                            # Vừa qua bàn cốt truyện lần đầu: game đã tự chuyển sang bàn mới rồi
                            need_next = False
                            self.log(t('log_next_stage'))
                        else:
                            if not self.select_next_stage(img):
                                raise Finished(t('done_story_end', runs=self.runs_done))
                            need_next = False
                            self.log(t('log_next_stage'))
                            continue
                    entered_stage = stage_title_gray(img)
                    self.act(STAGE_READY, 'stage', 'Ready')
                    stage_entered, story_skipped = True, False
                elif s == 'quick':
                    self.log(t('log_quick_off'))
                    self.act(QUICK_TOGGLE, 'quick', 'Quick Battling', spread=QUICK_SPREAD)
                else:
                    self.act(SELECT_TEAM, 'supporter', 'Select Team')
            elif s == 'clear':
                clear_seen = True
                self.pass_clear()
            elif s == 'result':
                if in_battle:
                    in_battle = False
                    self.runs_done += 1
                    if story_mode:
                        need_next, stage_entered, story_skipped = True, False, False
                    self.log(t('log_won', n=self.runs_done, total=self.total_text(),
                               secs=f'{time.time() - battle_started:.0f}'), 'win')
                    self.on_update(self)
                self.act(RESULT_CONFIRM, 'result', 'Confirm')
            elif s == 'covered':
                covered_since = covered_since or time.time()
                if time.time() - covered_since > UNKNOWN_POPUP_WAIT:
                    raise BotError(t('err_unknown_popup') + t('image', path=self.save_debug(img, 'unknown_popup')))
            elif conn_since:                    # vòng xoay chờ server giữa hai lần game báo mất kết nối
                if time.time() - conn_since > CONNECTION_WAIT:
                    raise BotError(t('err_connection', secs=f'{CONNECTION_WAIT:.0f}')
                                   + t('image', path=self.save_debug(img, 'connection')))
            else:
                if time.time() - still_since > STATIC_LIMIT:
                    raise BotError(t('err_static', secs=f'{STATIC_LIMIT:.0f}')
                                   + t('image', path=self.save_debug(img, 'unknown_screen')))
                if not in_battle and time.time() - known_at > UNKNOWN_LIMIT:
                    raise BotError(t('err_unknown_screen', secs=f'{UNKNOWN_LIMIT:.0f}')
                                   + t('image', path=self.save_debug(img, 'unknown_screen')))
                if in_battle and time.time() - battle_started > self.cfg.battle_timeout_min * 60:
                    raise BotError(t('err_battle_timeout', mins=f'{self.cfg.battle_timeout_min:g}')
                                   + t('image', path=self.save_debug(img, 'battle_timeout')))
            if s is None or s in ('covered', 'connection'):
                self._stop.wait(BATTLE_SLEEP if in_battle and s is None else LOOP_SLEEP)    # chỉ nghỉ khi chưa hành động; xong hành động thì xem màn kế tiếp ngay

    def _run(self):
        keep_awake(True)
        self.started = datetime.now()
        failed = False
        try:
            prepare = getattr(self.win, 'prepare', None)
            if prepare:
                if self.cfg.auto_restore and self.win.minimized():
                    restore_emulator(self.win, lambda: self.log(t('log_auto_restored'), 'warn'))
                try:
                    m = prepare()
                except Exception:
                    m = None
                if m is not None:
                    self.log(t('log_emu_methods', capture=m.get('capture', 'screencap'), ms=m.get('capture_ms', '?'),
                               touch=m.get('touch', 'input')))
                self.win.on_fallback = lambda old, new: self.log(t('log_emu_fallback', old=old, new=new), 'warn')
            self._loop()
        except Finished as e:
            self.outcome, self.result = 'done', str(e)
            self.log(self.result, 'done')
        except StopRequested:
            self.outcome, self.result = 'stopped', t('stopped')
            self.log(self.result, 'warn')
        except BotError as e:
            self.outcome, self.result = 'failed', str(e)
            self.log(self.result, 'error')
            failed = True
        except Exception as e:                       # lỗi không lường trước: vẫn báo rõ, không treo giao diện
            self.outcome, self.result = 'failed', t('err_unexpected', err=repr(e))
            self.log(self.result, 'error')
            failed = True
        finally:
            if failed:
                folder = self.dump_recent()
                if folder:
                    self.log(t('log_diag_saved', n=len(self._recent), folder=folder))
            keep_awake(False)
            self.write_history()
            self.on_update(self)

    def write_history(self):
        """Thêm một dòng vào logs/history.csv (tab Lịch sử)."""
        row = {'started': f'{self.started:%Y-%m-%d %H:%M:%S}',
               'minutes': f'{self.elapsed() / 60:.1f}',
               'battles': self.runs_done, 'target': self.cfg.runs, 'leif': self.leif_used,
               'outcome': self.outcome or '', 'result': self.result or '', 'mode': self.cfg.mode}
        try:
            new = not os.path.exists(HISTORY)
            with open(HISTORY, 'a', newline='', encoding='utf-8') as f:
                w = csv.DictWriter(f, fieldnames=HISTORY_FIELDS)
                if new:
                    w.writeheader()
                w.writerow(row)
        except OSError:
            pass


def read_history(limit=200):
    """Các lần chạy gần nhất (mới nhất trước)."""
    try:
        with open(HISTORY, encoding='utf-8', newline='') as f:
            rows = list(csv.DictReader(f))
    except OSError:
        return []
    rows.reverse()
    return rows[:limit] if limit else rows


# ================================================================== Ghi hình (chỉ chụp, không bấm)
class Recorder:
    """Chụp màn hình game trong lúc người dùng tự đánh, để lấy ảnh mẫu cho các màn chưa biết.
    Lưu khung hình khi màn hình đổi đáng kể, và khung hình ngay trước mỗi lần người dùng bấm chuột trái vào game
    (kèm tọa độ trên khung chuẩn trong clicks.csv). Không gửi bất kỳ thao tác nào vào game."""

    EVERY = 0.2
    CHANGE = 6.0            # chênh lệch trung bình (ảnh xám thu nhỏ) để coi là màn hình đã đổi
    MIN_GAP = 1.0           # giữa hai ảnh "màn hình đổi" ít nhất ngần ấy giây
    MAX_MINUTES = 30
    STOP_FLAG = os.path.join(LOGS, 'stop_record.flag')   # tạo file này để dừng bản ghi chạy bằng --record

    def __init__(self, window: GameWindow, on_log=None):
        self.win = window
        self.on_log = on_log or (lambda msg, level: print(msg))
        self._stop = threading.Event()
        self.thread = None
        self.folder = os.path.join(CALIB, f'record_{datetime.now():%Y%m%d_%H%M%S}')
        self.saved = 0

    def stop(self):
        self._stop.set()

    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _save(self, img, tag):
        self.saved += 1
        name = f'{self.saved:04d}_{datetime.now():%H%M%S}_{tag}.png'
        imwrite(os.path.join(self.folder, name), img)
        return name

    def _run(self):
        os.makedirs(self.folder, exist_ok=True)
        if os.path.exists(self.STOP_FLAG):         # cờ dừng còn sót từ lần trước
            os.remove(self.STOP_FLAG)
        self.on_log(t('rec_begin', folder=self.folder), 'info')
        last_small, last_saved_at, last = None, 0.0, None
        was_down = False
        started = next_capture = time.time()
        with open(os.path.join(self.folder, 'clicks.csv'), 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(['time', 'x', 'y', 'frame'])
            while (not self._stop.is_set() and time.time() - started < self.MAX_MINUTES * 60
                   and not os.path.exists(self.STOP_FLAG)):
                if not self.win.alive():
                    self.on_log(t('rec_game_closed'), 'warn')
                    break
                down = bool(win32api.GetAsyncKeyState(0x01) & 0x8000)     # chuột trái
                if down and not was_down and last is not None:
                    pos = self.win.cursor_on_game()
                    base = self.win.to_base(*pos) if pos else None
                    if base:
                        name = self._save(last, f'click_{base[0]}_{base[1]}')
                        w.writerow([f'{time.time() - started:.2f}', base[0], base[1], name])
                        f.flush()
                was_down = down
                if time.time() < next_capture:       # chuột kiểm tra mỗi 10 ms (cú bấm nhanh), chụp mỗi EVERY giây
                    time.sleep(0.01)
                    continue
                next_capture = time.time() + self.EVERY
                img = self.win.capture()
                if img is not None:
                    small = small_gray(img)
                    if last_small is None or (np.abs(small - last_small).mean() > self.CHANGE
                                               and time.time() - last_saved_at > self.MIN_GAP):
                        self._save(img, 'screen')
                        last_small, last_saved_at = small, time.time()
                    last = img
        self.on_log(t('rec_end', n=self.saved, folder=self.folder), 'info')


# ================================================================== Tự kiểm tra (offline)
def selftest():
    """Kiểm tra nhận diện trên ảnh hiệu chỉnh (không đụng tới game). Mọi ảnh được thu về khung chuẩn như bot chụp."""
    v = Vision()

    def load(*parts):
        return load_frame(os.path.join(CALIB, *parts))

    ready, popup, other = load('user_20261125', 'ready.png'), load('user_20261125', 'purchase_energy.png'), \
        load('user_20261125', 'sc_quests.png')
    info = v.energy_popup(popup)
    checks = {
        'ready: ready': v.ready_state(ready) == 'ready',
        'ready: auto_on': v.auto_on(ready),
        'ready: not energy popup': not v.is_energy_popup(ready),
        'popup: ready covered': v.ready_state(popup) == 'covered',
        'popup: is_energy_popup': v.is_energy_popup(popup),
        'popup: layout_ok': info.layout_ok,
        'popup: leif_selected': info.leif_selected,
        'quests: not ready': v.ready_state(other) is None,
        'quests: not energy popup': not v.is_energy_popup(other),
    }
    # Giả lập Skystone đang được chọn: đổi chỗ hai ô lựa chọn -> không được coi là đang chọn Leif
    x0, y0, x1, y1 = PE_LEIF_BOX
    swapped = popup.copy()
    left = popup[y0 - 8:y1 + 8, x0 - 8:x1 + 8].copy()
    right = popup[y0 - 8:y1 + 8, x0 - 8 + PE_STONE_DX:x1 + 8 + PE_STONE_DX].copy()
    swapped[y0 - 8:y1 + 8, x0 - 8:x1 + 8] = right
    swapped[y0 - 8:y1 + 8, x0 - 8 + PE_STONE_DX:x1 + 8 + PE_STONE_DX] = left
    checks['swapped: not leif_selected'] = not v.energy_popup(swapped).leif_selected
    # Ô Leif không có viền (chưa chọn gì), icon vẫn đúng chỗ -> không được bấm Buy
    plain = popup.copy()
    plain[y0 - 8:y1 + 8, x0 - 8:x1 + 8] = popup[y0 - 8:y1 + 8, x0 - 8 + PE_STONE_DX:x1 + 8 + PE_STONE_DX]
    plain[239:298, 293:358] = popup[239:298, 293:358]      # giữ lại icon Leif
    checks['no border: layout_ok'] = v.energy_popup(plain).layout_ok
    checks['no border: not leif_selected'] = not v.energy_popup(plain).leif_selected
    # Bản ghi một trận thắng 25/11: mỗi khung phải được nhận đúng màn (khung không liệt kê = đang đánh / chuyển cảnh)
    rec = os.path.join(CALIB, 'record_20261125_085053')
    expect = {1: 'ready', 2: 'ready', 3: 'ready', 37: 'clear', 38: 'clear', 40: 'result', 41: 'result',
              42: 'result', 43: 'try_again', 45: 'supporter', 47: 'ready', 48: 'ready'}
    loose = {36, 39, 44, 46}        # khung chuyển cảnh / hiệu ứng chạm che nút: chấp nhận None hoặc màn kề bên
    wrong = []
    paths = sorted(glob.glob(os.path.join(rec, '0*.png')))
    for path in paths:
        n = int(os.path.basename(path)[:4])
        got = v.screen(load_frame(path))
        if n in loose:
            print(f'  frame {n:2d}: {got}')
        elif got != expect.get(n):
            wrong.append(f'{n}: {got} (expected {expect.get(n)})')
    checks['record: frames found'] = len(paths) > 0
    checks['record: every frame classified'] = not wrong
    for w in wrong:
        print('  wrong frame', w)
    # Popup thật khi bấm Start lúc thiếu Energy (25/11): tiêu đề "Insufficient Energy"
    live = load('live_20261125_energy', 'insufficient_energy.png')
    checks['insufficient: is_energy_popup'] = v.is_energy_popup(live)
    checks['insufficient: leif_selected'] = v.energy_popup(live).leif_selected
    # Bản ghi vào màn xếp đội từ màn thông tin bàn đánh (25/11)
    rec2 = os.path.join(CALIB, 'record_20261125_162412')
    want2 = {1: 'stage', 2: 'stage', 3: None, 4: 'supporter', 5: 'supporter', 7: 'ready'}
    for n, want in want2.items():
        path = glob.glob(os.path.join(rec2, f'{n:04d}_*.png'))[0]
        checks[f'stage record frame {n}: {want}'] = v.screen(load_frame(path)) == want
    # Popup "Friend" mời kết bạn với supporter (25/11): nhận là 'friend', không nhầm với popup mua Energy (cũng Cancel)
    friend = load('live_20261125_popups', 'friend_request.png')
    checks['friend popup: friend'] = v.screen(friend) == 'friend'
    checks['energy popup: not friend'] = v.screen(popup) == 'energy_popup'
    # Màn xếp đội ở chế độ Quick Battling (25/11): nhận là 'quick', không phải 'ready' / màn lạ
    quick = load('live_20261125_popups', 'quick_battling.png')
    checks['quick battling: quick'] = v.screen(quick) == 'quick'
    checks['normal ready: not quick'] = v.screen(ready) == 'ready'
    # Bàn Hard (26/11): ô chọn độ khó đẩy công tắc AUTO xuống thấp hơn
    hard = load('live_20261126_hard', 'ready_hard.png')
    checks['hard stage: ready'] = v.screen(hard) == 'ready'
    checks['hard stage: auto on'] = v.auto_check(hard) == 'on'
    # ... và màn CLEAR không có Stage Mission: chữ CLEAR nhỏ hơn, nằm cao hơn
    checks['hard stage: clear'] = v.screen(load('live_20261126_hard', 'clear_top.png')) == 'clear'
    # Cảnh truyện giữa lúc auto + popup xác nhận bỏ qua (26/11); popup không được nhầm với dải mất kết nối
    story = 'user_20261126_story'
    scene = load(story, 'story.png')
    checks['story scene: skip button'] = v.screen(scene) == 'skip'
    checks['dark story scene: skip button'] = v.screen(load(story, 'story2.png')) == 'skip'
    checks['battle cutscene: skip button'] = v.screen(
        load('live_20261126_story', 'battle_cutscene.png')) == 'skip'
    point = v.skip_point(scene)
    checks['skip button: point on the button'] = point is not None and abs(point[0] - 916) <= 6
    checks['skip popup: story_skip'] = v.screen(load(story, 'skip_popup.png')) == 'story_skip'
    # Màn thông tin bàn Episode 3 (26/11): ảnh nền tối, thêm nút Trust Level bên trái 2 nút tròn
    checks['dark stage info: stage'] = v.screen(load('live_20261126_ep3', 'stage_dark.png')) == 'stage'
    # Màn Ready chưa chọn supporter (25/11): không có công tắc AUTO -> vẫn chạy được
    nosup = load('user_20261125', 'ready_no_supporter.png')
    checks['no supporter: ready'] = v.screen(nosup) == 'ready'
    checks['no supporter: auto_check'] = v.auto_check(nosup) == 'no_supporter'
    checks['with supporter: auto on'] = v.auto_check(ready) == 'on'
    # Popup "Hero Friendship Level Increase" đè lên màn MVP (25/11): phải nhận là 'tap_close', không phải màn MVP
    pop = load('live_20261125_popups', 'friendship_level_up.png')
    checks['friendship popup: tap_close'] = v.screen(pop) == 'tap_close'
    checks['friendship popup: point on text'] = (v.tap_close_point(pop) or (0, 0))[0] in range(536, 602)
    # Bàn cốt truyện chưa qua lần đầu (11/12, giả lập): nút "Start Quest" viền vàng thay cho "Start"
    sq = load('emu_20261211', 'ready_start_quest.png')
    checks['start quest: ready'] = v.screen(sq) == 'ready'
    checks['start quest: auto on'] = v.auto_check(sq) == 'on'
    print(f'popup info: {info}')
    for name, ok in checks.items():
        print(f'{"OK  " if ok else "FAIL"} {name}')
    return all(checks.values())


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        sys.exit(0 if selftest() else 1)
    if '--record' in sys.argv:          # ghi hình không cần giao diện; dừng bằng file logs/stop_record.flag
        os.makedirs(LOGS, exist_ok=True)
        if os.path.exists(Recorder.STOP_FLAG):
            os.remove(Recorder.STOP_FLAG)
        gw = GameWindow()
        if not gw.find():
            sys.exit(t('err_no_window'))
        rec = Recorder(gw, on_log=lambda m, _l: print(m, flush=True))
        rec._run()
