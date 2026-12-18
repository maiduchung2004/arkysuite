"""Repeat Battle (Specialty Change) - engine đánh lặp một bàn cho các nhiệm vụ Specialty Change của Epic Seven
bản Steam (PC client).

- Chụp màn hình ngầm bằng PrintWindow, click ngầm bằng PostMessage (giống tool Secret Shop).
- Mọi tọa độ tính trên khung chuẩn BASE_W x BASE_H (960x540, shared/base_frame.py) rồi quy đổi theo kích thước cửa sổ
  hiện tại.
- Nguyên tắc an toàn: chỉ bấm khi nhận ra đúng màn hình; gặp màn hình lạ thì dừng (lưu ảnh vào logs/).
  Popup Purchase Energy: chỉ được mua bằng Leif (khi người dùng bật), không bao giờ bấm lựa chọn Skystone.
"""
from __future__ import annotations

import csv
import glob
import ctypes
import json
import os
import random
import sys
import threading
import time
from dataclasses import asdict, dataclass
from datetime import datetime

import cv2
import numpy as np
import win32api

from i18n import t      # i18n.py tự thêm shared/ vào sys.path
from adb_game import AdbError, AdbGame, restore_emulator
from bot_base import DiagBuffer, VisionMixin, prepare_emulator
import steam_window
# dùng ở đây và để app.py, build_assets.py, tests nhập từ arb như trước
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
NO_SUPPORTER_ALLOWED_REGION = (520, 346, 680, 411)   # "Supporters cannot participate." (Hunt / Spirit Altar)
# Popup chật kho (Hero / Artifact / Equipment) trên màn Ready
INV_TITLE_REGION = (335, 130, 625, 205)
INV_BUTTONS_REGION = (220, 330, 740, 418)
# Popup Connection Unlocked (bấm OK)
CONN_UNLOCK_TITLE_REGION = (335, 110, 625, 185)
CONN_UNLOCK_OK_REGION = (380, 345, 580, 430)
CONN_UNLOCK_OK = (480, 388)
# Màn Ready kiểu Story Team (nhãn xanh góc trên trái): chờ người dùng tự xếp đội
STORY_TEAM_REGION = (105, 52, 300, 96)
STORY_TEAM_SLOTS_REGION = (130, 180, 500, 410)   # vùng 3 ô đội hình vàng nháy khi chưa xếp đủ tướng
STORY_TEAM_YELLOW_PX = 500
# Tự bật AUTO (khi bật tuỳ chọn Auto always on): định vị công tắc trên Ready và nút AUTO tắt trong trận
READY_AUTO_DX = 99
READY_AUTO_SPREAD = (8, 4)
BATTLE_AUTO_REGION = (805, 0, 885, 60)
BATTLE_AUTO_THRESHOLD = 0.90
BATTLE_AUTO_EVERY = 1.2
BATTLE_AUTO_SPREAD = (6, 6)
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
SUPPORTER_TITLE_REGION = (139, 39, 416, 115)
SELECT_TEAM_REGION = (730, 462, 895, BASE_H)
SELECT_TEAM = (810, 498)
SUPPORTER_READY_HEART_REGION = (565, 137, 665, 230)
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
# Friendly Stage: cổng Clear Portal ở giữa màn, popup xác nhận Stop Exploring, và 4 nút hướng N / W / E / S
CLEAR_PORTAL_REGION = (400, 140, 560, 270)
CLEAR_PORTAL_TAP = (478, 255)
CLEAR_PORTAL_TITLE_REGION = (380, 130, 580, 195)
CLEAR_PORTAL_BUTTONS_REGION = (295, 325, 665, 415)
STOP_EXPLORING_BTN = (560, 370)
FRIENDLY_DIR_REGIONS = {
    'N': (60, 154, 130, 224),
    'W': (60, 348, 130, 418),
    'E': (829, 154, 899, 224),
    'S': (829, 348, 899, 418),
}
FRIENDLY_DIR_THRESHOLD = 0.72
FRIENDLY_DIR_RED_PX = 20
FRIENDLY_DIR_SPREAD = (12, 12)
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
# -> hạ SETTLE_DEFAULT xuống 0.08 s; ACT_RETRY theo từng màn (ACT_RETRY_STATE, chỉ Steam).
SETTLE = {'result': 0.8}   # chờ ngần ấy giây sau khi màn hiện rồi mới bấm nút (màn MVP có hiệu ứng mở đầu)
# Confirm màn MVP mà dẫn về màn chọn bàn (Cốt truyện, hoặc trận cuối của lượt chạy): đo 14/12 trên Steam, bấm ~0.99 s bị
# bỏ qua 2/3 lần (dẫn sang Try again: nhận 4/4) -> chờ 1.0 s (bấm ~1.2 s như đợt 26/11: 42/42). Bản Android giữ 800 ms.
SETTLE_RESULT_TO_STAGE = 1.0
# Confirm được nhận thì màn MVP sang Try again sau ~0.28 s (về màn chọn bàn: ~0.64 s) -> bị bỏ qua thì bấm lại sau 1.5 s;
# các màn chuyển nhanh: 1.8-2.0 s (có đệm chống lag)
ACT_RETRY_STATE = {'result': 1.5, 'stage': 2.0, 'try_again': 1.8, 'supporter': 1.8}
SETTLE_DEFAULT = 0.08
GONE_HOLD = 0.6             # rời sang màn lạ: màn cũ phải biến mất liên tục ngần ấy giây
GONE_HOLD_STATE = {'ready': 1.0, 'story_team': 1.5, 'result': 0.8}   # riêng Start / Confirm MVP giữ lâu hơn để tránh hiệu ứng chạm che nút
AUTO_CONFIRM = 0.5          # chờ xác nhận ngắn trước khi kết luận AUTO tắt (tránh màn Ready đang fade-in)
STORY_TEAM_LEFT_HOLD = 2.0  # màn Story Team: chờ khác 'story_team' liên tục ngần ấy giây (tránh hiệu ứng thanh kiếm mở đầu)
# màn CLEAR: chạm lần đầu sau ngần ấy giây. Đo 26/11: chạm lúc 0.49 / 0.63 / 0.89 s đều được nhận (6/6); 0.35 -> ~0.5 s
CLEAR_FIRST = 0.35
CLEAR_DELAY = 1.0          # ... chưa qua màn thì chạm lại sau mỗi ngần ấy giây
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


MAX_CONTENT_W = 1184       # chiều rộng nội dung tối đa của E7 ở chiều cao 540 (~2368x1080); rộng hơn có viền 2 bên


def to_base(img):
    """Thu ảnh về khung chuẩn như khi bot chụp: ~16:9 -> 960x540; máy tính bảng (hẹp hơn 16:9) cắt dải 16:9 ở giữa rồi
    thu về 960x540; điện thoại rộng (>16:9) giữ tỉ lệ với cao 540. Đúng cỡ thì giữ nguyên."""
    h, w = img.shape[:2]
    if w / h < BASE_W / BASE_H - 0.02:
        band = round(w * BASE_H / BASE_W)
        y0 = (h - band) // 2
        img = img[y0:y0 + band]
        h = band
    size = (round(w * BASE_H / h), BASE_H) if w / h > BASE_W / BASE_H + 0.02 else (BASE_W, BASE_H)
    if (w, h) == size:
        return img
    return cv2.resize(img, size, interpolation=cv2.INTER_AREA if h > BASE_H else cv2.INTER_LINEAR)


def layout(img):
    """Độ dời ngang (dx_l, dx_c, dx_r) của 3 nhóm neo trái / giữa / phải trên ảnh đã qua to_base()."""
    bw = img.shape[1]
    bar = max(0, (bw - MAX_CONTENT_W) // 2)
    return bar, (bw - BASE_W) // 2, (bw - bar) - BASE_W


def shift_reg(region, dx, bw):
    x0, y0, x1, y1 = region
    return max(0, x0 + dx), y0, min(bw, x1 + dx), y1


def shift_pt(point, dx):
    return point[0] + dx, point[1]


def load_frame(path):
    """Ảnh hiệu chỉnh (ảnh gốc nhiều cỡ, hoặc ảnh cũ đã lưu ở khung 966x543) thu về khung chuẩn; None nếu không đọc được."""
    img = imread(path)
    return None if img is None else to_base(img)


class EmuWindow(AdbGame):
    """Cửa sổ giả lập Android (adb_game.AdbGame): hỗ trợ cả màn hình 16:9, máy tính bảng (4:3/16:10) và điện thoại rộng."""

    def capture(self):
        img = self.capture_raw()
        if img is None or img.max() < 10:
            return None
        self.frame_width = img.shape[1]
        return to_base(img)

    def _to_device(self, bx, by):
        w, h = self.size
        if not w:
            self.capture_raw()
            w, h = self.size
        if not w:
            raise AdbError('no screen size')
        if w / h < BASE_W / BASE_H - 0.02:
            band = round(w * BASE_H / BASE_W)
            y0 = (h - band) // 2
            return int(round(bx * w / BASE_W)), y0 + int(round(by * band / BASE_H))
        if w / h > BASE_W / BASE_H + 0.02:
            bw = round(w * BASE_H / h)
            return int(round(bx * w / bw)), int(round(by * h / BASE_H))
        return int(round(bx * w / BASE_W)), int(round(by * h / BASE_H))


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


class Vision(VisionMixin):
    SCREEN_THRESHOLD = SCREEN_THRESHOLD
    COVERED_BRIGHT = COVERED_BRIGHT
    NAMES = ('ready_title', 'start_btn', 'start_quest_btn', 'auto_on', 'no_supporter', 'no_supporter_allowed',
             'inv_title', 'inv_buttons', 'conn_unlock_title', 'conn_unlock_ok', 'story_team_badge',
             'ready_auto_label', 'battle_auto_off',
             'pe_subtitle', 'pe_leif', 'pe_stone', 'pe_buttons',
             'clear_text', 'clear_text_top', 'result_confirm', 'result_details', 'try_again', 'leave_lobby', 'supporter_title',
             'select_team', 'tap_close', 'stage_ready', 'stage_view_story', 'stage_icons', 'supporter_ready_heart',
             'quick_btn', 'quick_toggle_on', 'friend_title', 'friend_text', 'friend_buttons',
             'skip_btn', 'skip_text', 'skip_buttons',
             'clear_portal', 'clear_portal_title', 'clear_portal_buttons', 'dir_n', 'dir_w', 'dir_e', 'dir_s')

    def __init__(self):
        self.t = {}
        for name in self.NAMES:
            img = imread(os.path.join(ASSETS, f'{name}.png'))
            if img is None:
                raise FileNotFoundError(t('err_assets_missing', name=name))
            self.t[name] = img
        self.g_dir = {k: cv2.cvtColor(self.t[f'dir_{k.lower()}'], cv2.COLOR_BGR2GRAY) for k in FRIENDLY_DIR_REGIONS}
        self._tmean = {k: max(1.0, float(v.mean())) for k, v in self.t.items()}

    def ready_state(self, img):
        """'ready': màn Ready không bị che; 'covered': màn Ready bị popup / vòng chờ phủ tối; None: màn khác."""
        dx_l, _, dx_r = layout(img)
        bw = img.shape[1]
        s1, b1 = self._mark(img, 'ready_title', shift_reg(READY_TITLE_REGION, dx_l, bw))
        if s1 < SCREEN_THRESHOLD:
            return None
        start_reg = shift_reg(START_REGION, dx_r, bw)
        s2, b2 = self._mark(img, 'start_btn', start_reg)
        if s2 < SCREEN_THRESHOLD:
            s2, b2 = self._mark(img, 'start_quest_btn', start_reg)
        if s2 < SCREEN_THRESHOLD:
            return None
        return 'ready' if min(b1, b2) > COVERED_BRIGHT else 'covered'

    # Dải xanh "There was a connection error. Please try to connect again." của game, nửa dưới dải trống (dùng chung
    # với Secret Shop: shared/steam_window.py)
    @staticmethod
    def is_connection_error(img):
        if img.shape[1] > BASE_W:
            dx_c = layout(img)[1]
            img = img[:, dx_c:dx_c + BASE_W]
        return steam_window.connection_error(img)

    def diagnose(self, img):
        """Top 5 điểm so khớp mẫu trên `img` cho dòng [diag] khi dừng vì lỗi."""
        dx_l, dx_c, dx_r = layout(img)
        bw = img.shape[1]
        checks = (('ready_title', shift_reg(READY_TITLE_REGION, dx_l, bw)),
                  ('start_btn', shift_reg(START_REGION, dx_r, bw)),
                  ('clear_text_top', shift_reg(CLEAR_TOP_REGION, dx_c, bw)),
                  ('result_confirm', shift_reg(RESULT_CONFIRM_REGION, dx_r, bw)),
                  ('try_again', shift_reg(TRY_AGAIN_REGION, dx_r, bw)),
                  ('select_team', shift_reg(SELECT_TEAM_REGION, dx_r, bw)),
                  ('pe_subtitle', shift_reg(PE_SUBTITLE_REGION, dx_c, bw)),
                  ('tap_close', shift_reg(TAP_CLOSE_REGION, dx_c, bw)))
        scored = sorted(((self.best(img, self.t[k], reg)[0], k) for k, reg in checks), reverse=True)
        return ' '.join(f'{k}={s:.2f}' for s, k in scored[:5])

    def screen(self, img):
        """Tên màn hình đang hiện: 'connection' (game báo mất kết nối), 'energy_popup', 'ready', 'covered' (màn Ready
        bị phủ tối), 'supporter', 'clear', 'result' (màn MVP), 'try_again', hoặc None (đang đánh / chuyển cảnh / màn
        lạ)."""
        dx_l, dx_c, dx_r = layout(img)
        bw = img.shape[1]
        if self.is_connection_error(img):
            return 'connection'
        if self.is_energy_popup(img):
            return 'energy_popup'
        if self.best(img, self.t['inv_title'], shift_reg(INV_TITLE_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD and \
                self.best(img, self.t['inv_buttons'], shift_reg(INV_BUTTONS_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD:
            return 'inventory_full'
        if self.best(img, self.t['conn_unlock_title'], shift_reg(CONN_UNLOCK_TITLE_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD and \
                self.best(img, self.t['conn_unlock_ok'], shift_reg(CONN_UNLOCK_OK_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD:
            return 'connection_unlocked'
        if self.best(img, self.t['skip_text'], shift_reg(SKIP_TEXT_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD and \
                self.best(img, self.t['skip_buttons'], shift_reg(SKIP_BUTTONS_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD:
            return 'story_skip'
        if self.skip_point(img):
            return 'skip'
        if all(self.best(img, self.t[name], shift_reg(region, dx_c, bw))[0] >= SCREEN_THRESHOLD for name, region in (
                ('friend_title', FRIEND_TITLE_REGION), ('friend_text', FRIEND_TEXT_REGION),
                ('friend_buttons', FRIEND_BUTTONS_REGION))):
            return 'friend'
        if self.best(img, self.t['clear_portal_title'], shift_reg(CLEAR_PORTAL_TITLE_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD and \
                self.best(img, self.t['clear_portal_buttons'], shift_reg(CLEAR_PORTAL_BUTTONS_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD:
            return 'clear_portal_popup'
        if self.tap_close_point(img):
            return 'tap_close'
        quick_reg = shift_reg(QUICK_REGION, dx_r, bw)
        if self._bright_match(img, 'quick_btn', quick_reg) and \
                self._bright_match(img, 'quick_toggle_on', quick_reg):
            return 'quick'
        state = self.ready_state(img)
        if state:
            if self._bright_match(img, 'story_team_badge', shift_reg(STORY_TEAM_REGION, dx_l, bw)):
                return 'story_team'
            return state
        if self._bright_match(img, 'select_team', shift_reg(SELECT_TEAM_REGION, dx_r, bw)) and \
                self._bright_match(img, 'supporter_title', shift_reg(SUPPORTER_TITLE_REGION, dx_l, bw)) and \
                self._bright_match(img, 'supporter_ready_heart', shift_reg(SUPPORTER_READY_HEART_REGION, dx_r, bw)):
            return 'supporter'
        # độ sáng chỉ xét ở nút Ready / View Story (popup phủ tối cả nút); 2 nút vuông nằm trên ảnh nền của bàn, nền tối
        # (Episode 3) làm chúng tối hơn mẫu dù không có popup
        stage_reg = shift_reg(STAGE_READY_REGION, dx_r, bw)
        if (self._bright_match(img, 'stage_ready', stage_reg)
                or self._bright_match(img, 'stage_view_story', stage_reg)) and \
                self.best(img, self.t['stage_icons'], shift_reg(STAGE_ICONS_REGION, dx_r, bw))[0] >= SCREEN_THRESHOLD:
            return 'stage'
        if self._bright_match(img, 'result_confirm', shift_reg(RESULT_CONFIRM_REGION, dx_r, bw)) and \
                self._bright_match(img, 'result_details', shift_reg(RESULT_DETAILS_REGION, dx_r, bw)):
            return 'result'
        if self._bright_match(img, 'try_again', shift_reg(TRY_AGAIN_REGION, dx_r, bw)) and \
                self._bright_match(img, 'leave_lobby', shift_reg(LEAVE_LOBBY_REGION, dx_l, bw)):
            return 'try_again'
        if self.best(img, self.t['clear_text'], shift_reg(CLEAR_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD or \
                self.best(img, self.t['clear_text_top'], shift_reg(CLEAR_TOP_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD:
            return 'clear'
        if self._bright_match(img, 'clear_portal', shift_reg(CLEAR_PORTAL_REGION, dx_c, bw)):
            return 'clear_portal'
        if self.friendly_dir(img) is not None:
            return 'friendly_dir'
        return None

    _SCREEN_ORDER = ('connection', 'energy_popup', 'inventory_full', 'connection_unlocked', 'story_skip', 'skip',
                     'friend', 'clear_portal_popup', 'tap_close', 'quick', 'ready_group', 'supporter', 'stage',
                     'result', 'try_again', 'clear', 'clear_portal', 'friendly_dir')
    _SCREEN_RANK = {name: i for i, name in enumerate(_SCREEN_ORDER)}

    def _match_only(self, img, state, dx_l, dx_c, dx_r, bw):
        if state == 'connection':
            return self.is_connection_error(img)
        if state == 'energy_popup':
            return self.is_energy_popup(img)
        if state == 'inventory_full':
            return (self.best(img, self.t['inv_title'], shift_reg(INV_TITLE_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD
                    and self.best(img, self.t['inv_buttons'], shift_reg(INV_BUTTONS_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD)
        if state == 'connection_unlocked':
            return (self.best(img, self.t['conn_unlock_title'], shift_reg(CONN_UNLOCK_TITLE_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD
                    and self.best(img, self.t['conn_unlock_ok'], shift_reg(CONN_UNLOCK_OK_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD)
        if state == 'story_skip':
            return (self.best(img, self.t['skip_text'], shift_reg(SKIP_TEXT_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD
                    and self.best(img, self.t['skip_buttons'], shift_reg(SKIP_BUTTONS_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD)
        if state == 'skip':
            return self.skip_point(img) is not None
        if state == 'friend':
            return all(self.best(img, self.t[n], shift_reg(r, dx_c, bw))[0] >= SCREEN_THRESHOLD for n, r in (
                ('friend_title', FRIEND_TITLE_REGION), ('friend_text', FRIEND_TEXT_REGION),
                ('friend_buttons', FRIEND_BUTTONS_REGION)))
        if state == 'clear_portal_popup':
            return (self.best(img, self.t['clear_portal_title'], shift_reg(CLEAR_PORTAL_TITLE_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD
                    and self.best(img, self.t['clear_portal_buttons'], shift_reg(CLEAR_PORTAL_BUTTONS_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD)
        if state == 'tap_close':
            return self.tap_close_point(img) is not None
        if state == 'quick':
            quick_reg = shift_reg(QUICK_REGION, dx_r, bw)
            return (self._bright_match(img, 'quick_btn', quick_reg)
                    and self._bright_match(img, 'quick_toggle_on', quick_reg))
        if state == 'ready_group':
            return bool(self.ready_state(img))
        if state == 'supporter':
            return (self._bright_match(img, 'select_team', shift_reg(SELECT_TEAM_REGION, dx_r, bw))
                    and self._bright_match(img, 'supporter_title', shift_reg(SUPPORTER_TITLE_REGION, dx_l, bw))
                    and self._bright_match(img, 'supporter_ready_heart', shift_reg(SUPPORTER_READY_HEART_REGION, dx_r, bw)))
        if state == 'stage':
            stage_reg = shift_reg(STAGE_READY_REGION, dx_r, bw)
            return ((self._bright_match(img, 'stage_ready', stage_reg)
                     or self._bright_match(img, 'stage_view_story', stage_reg))
                    and self.best(img, self.t['stage_icons'], shift_reg(STAGE_ICONS_REGION, dx_r, bw))[0] >= SCREEN_THRESHOLD)
        if state == 'result':
            return (self._bright_match(img, 'result_confirm', shift_reg(RESULT_CONFIRM_REGION, dx_r, bw))
                    and self._bright_match(img, 'result_details', shift_reg(RESULT_DETAILS_REGION, dx_r, bw)))
        if state == 'try_again':
            return (self._bright_match(img, 'try_again', shift_reg(TRY_AGAIN_REGION, dx_r, bw))
                    and self._bright_match(img, 'leave_lobby', shift_reg(LEAVE_LOBBY_REGION, dx_l, bw)))
        if state == 'clear':
            return (self.best(img, self.t['clear_text'], shift_reg(CLEAR_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD
                    or self.best(img, self.t['clear_text_top'], shift_reg(CLEAR_TOP_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD)
        if state == 'clear_portal':
            return self._bright_match(img, 'clear_portal', shift_reg(CLEAR_PORTAL_REGION, dx_c, bw))
        if state == 'friendly_dir':
            return self.friendly_dir(img) is not None
        return False

    def is_screen(self, img, state):
        """Kiểm nhanh ngay trước khi bấm: kiểm `state` trước (~1-2 ms khi đã rời màn), và chỉ khi khớp mới kiểm các màn
        có thứ tự ưu tiên cao hơn trong screen(img) để không bao giờ trả kết quả lệch."""
        dx_l, dx_c, dx_r = layout(img)
        bw = img.shape[1]
        if state == 'ready':
            if not (self.ready_state(img) == 'ready' and not self._bright_match(
                    img, 'story_team_badge', shift_reg(STORY_TEAM_REGION, dx_l, bw))):
                return False
            rank = self._SCREEN_RANK['ready_group']
        elif state == 'story_team':
            if not (bool(self.ready_state(img)) and self._bright_match(
                    img, 'story_team_badge', shift_reg(STORY_TEAM_REGION, dx_l, bw))):
                return False
            rank = self._SCREEN_RANK['ready_group']
        elif state == 'covered':
            if not (self.ready_state(img) == 'covered' and not self._bright_match(
                    img, 'story_team_badge', shift_reg(STORY_TEAM_REGION, dx_l, bw))):
                return False
            rank = self._SCREEN_RANK['ready_group']
        elif state in self._SCREEN_RANK:
            if not self._match_only(img, state, dx_l, dx_c, dx_r, bw):
                return False
            rank = self._SCREEN_RANK[state]
        else:
            return self.screen(img) == state
        for higher in self._SCREEN_ORDER[:rank]:
            if self._match_only(img, higher, dx_l, dx_c, dx_r, bw):
                return False
        return True

    def friendly_dir(self, img):
        """Friendly Stage: tìm các nút hướng N/E/S/W; ưu tiên hướng có chữ màu đỏ dẫn ra Clear Portal."""
        _, dx_c, _ = layout(img)
        bw = img.shape[1]
        hits = []
        for k in ('N', 'E', 'S', 'W'):
            x0, y0, x1, y1 = shift_reg(FRIENDLY_DIR_REGIONS[k], dx_c, bw)
            tpl = self.g_dir[k]
            roi = cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
            res = cv2.matchTemplate(roi, tpl, cv2.TM_CCOEFF_NORMED)
            _, score, _, loc = cv2.minMaxLoc(res)
            if score < FRIENDLY_DIR_THRESHOLD:
                continue
            th, tw = tpl.shape[:2]
            cx, cy = x0 + loc[0] + tw // 2, y0 + loc[1] + th // 2
            inner = img[cy - 12:cy + 12, cx - 12:cx + 12]
            r = inner[:, :, 2].astype(np.int16)
            red_px = int(((r > 160) & (r - inner[:, :, 0] > 100) & (r - inner[:, :, 1] > 50)).sum())
            hits.append((k, (cx, cy), red_px >= FRIENDLY_DIR_RED_PX))
        if not hits:
            return None
        for hit in hits:
            if hit[2]:
                return hit
        return hits[0]

    def skip_point(self, img):
        '''Tâm nút "Skip >" ở góc trên phải nếu đang hiện (sáng: popup phủ lên làm tối nút), ngược lại None.'''
        dx_r = layout(img)[2]
        score, bright, (x, y, tw, th) = self._locate(img, 'skip_btn', shift_reg(SKIP_CORNER_REGION, dx_r, img.shape[1]))
        if score < SCREEN_THRESHOLD or bright <= COVERED_BRIGHT:
            return None
        return x + tw // 2, y + th // 2

    def tap_close_point(self, img):
        """Tâm dòng "Tap to close." nếu đang có popup báo tin, ngược lại None."""
        dx_c = layout(img)[1]
        score, (x, y) = self.best(img, self.t['tap_close'], shift_reg(TAP_CLOSE_REGION, dx_c, img.shape[1]))
        if score < SCREEN_THRESHOLD:
            return None
        th, tw = self.t['tap_close'].shape[:2]
        return x + tw // 2, y + th // 3          # giữa dòng chữ (mũi tên nằm ở phần dưới ảnh mẫu)

    def auto_on(self, img):
        dx_r = layout(img)[2]
        return self._bright_match(img, 'auto_on', shift_reg(AUTO_REGION, dx_r, img.shape[1]))

    def story_team_has_empty(self, img):
        """Màn Story Team vẫn còn ô vàng nháy (chưa xếp đủ tướng)."""
        x0, y0, x1, y1 = shift_reg(STORY_TEAM_SLOTS_REGION, layout(img)[1], img.shape[1])
        roi = img[y0:y1, x0:x1]
        b, g, r = roi[:, :, 0].astype(np.int16), roi[:, :, 1].astype(np.int16), roi[:, :, 2].astype(np.int16)
        return int(((r > 200) & (g > 180) & (r - b > 80) & (g - b > 60)).sum()) >= STORY_TEAM_YELLOW_PX

    def no_supporter(self, img):
        """Màn Ready chưa chọn supporter hoặc bàn không cho supporter (Hunt / Spirit Altar): không có công tắc AUTO."""
        dx_r = layout(img)[2]
        bw = img.shape[1]
        return (self._bright_match(img, 'no_supporter', shift_reg(NO_SUPPORTER_REGION, dx_r, bw))
                or self._bright_match(img, 'no_supporter_allowed', shift_reg(NO_SUPPORTER_ALLOWED_REGION, dx_r, bw)))

    def auto_check(self, img):
        """'on': công tắc AUTO đang bật; 'no_supporter': không có công tắc để xem; 'off': có công tắc mà đang tắt."""
        if self.auto_on(img):
            return 'on'
        if self.ready_auto_point(img) is not None:
            return 'off'
        return 'no_supporter' if self.no_supporter(img) else 'off'

    def ready_auto_point(self, img):
        """Tâm công tắc AUTO trên màn Ready (dù đang tắt), None nếu không thấy chữ AUTO."""
        dx_r = layout(img)[2]
        score, bright, (x, y, _, th) = self._locate(img, 'ready_auto_label', shift_reg(AUTO_REGION, dx_r, img.shape[1]))
        if score < SCREEN_THRESHOLD or bright <= COVERED_BRIGHT:
            return None
        return x + READY_AUTO_DX, y + th // 2

    def battle_auto_off_point(self, img):
        """Tâm nút AUTO ở góc trên phải trong trận nếu đang tắt, ngược lại None."""
        dx_r = layout(img)[2]
        score, bright, (x, y, tw, th) = self._locate(
            img, 'battle_auto_off', shift_reg(BATTLE_AUTO_REGION, dx_r, img.shape[1]))
        if score < BATTLE_AUTO_THRESHOLD or bright <= COVERED_BRIGHT:
            return None
        return x + tw // 2, y + th // 2

    def is_energy_popup(self, img):
        dx_c = layout(img)[1]
        bw = img.shape[1]
        return (self.best(img, self.t['pe_subtitle'], shift_reg(PE_SUBTITLE_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD
                and self.best(img, self.t['pe_buttons'], shift_reg(PE_BUTTONS_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD)

    @staticmethod
    def border(img, box):
        """Độ sáng viền của một ô lựa chọn: mỗi cạnh lấy đường sáng nhất trong ±6px quanh vị trí đo, rồi lấy điểm tối
        nhất (bách phân vị 10) dọc cạnh - viền phải chạy liền; trả về cạnh tối nhất trong 4 cạnh."""
        x0, y0, x1, y1 = box
        pad, inset = 6, 15                                              # bỏ góc bo tròn

        def min_gr(patch):
            return np.minimum(patch[..., 1], patch[..., 2]).astype(np.float32)

        edges = (min_gr(img[y0 - pad:y0 + pad, x0 + inset:x1 - inset]).max(axis=0),
                 min_gr(img[y1 - pad:y1 + pad, x0 + inset:x1 - inset]).max(axis=0),
                 min_gr(img[y0 + inset:y1 - inset, x0 - pad:x0 + pad]).max(axis=1),
                 min_gr(img[y0 + inset:y1 - inset, x1 - pad:x1 + pad]).max(axis=1))
        return float(min(np.percentile(e, 10) for e in edges))

    def energy_popup(self, img):
        dx_c = layout(img)[1]
        bw = img.shape[1]
        x0, y0, x1, y1 = PE_LEIF_BOX
        return EnergyPopup(
            leif_icon=self.best(img, self.t['pe_leif'], shift_reg(PE_LEIF_REGION, dx_c, bw))[0],
            stone_icon=self.best(img, self.t['pe_stone'], shift_reg(PE_STONE_REGION, dx_c, bw))[0],
            leif_border=self.border(img, (x0 + dx_c, y0, x1 + dx_c, y1)),
            stone_border=self.border(img, (x0 + dx_c + PE_STONE_DX, y0, x1 + dx_c + PE_STONE_DX, y1)),
        )


# ================================================================== Cài đặt
@dataclass
class Settings:
    runs: int = 10                       # số trận cần đánh (hoặc số bàn ở chế độ Cốt truyện)
    mode: str = 'repeat'                 # 'repeat': lặp một bàn; 'story': tự sang bàn kế tiếp trong chương
    buy_energy_with_leif: bool = False   # hết Energy thì mua bằng Leif (1 Leif = 80 Energy)
    # số Leif tối đa được dùng trong một lần chạy (0 = không giới hạn, ô trống trên giao diện). Mặc định 1 (17/12, như
    # bản Android): đây là tiêu tiền trong game. Người đã lưu cài đặt giữ đúng số đã lưu, kể cả 0
    max_leif: int = 1
    battle_timeout_min: float = 10.0     # một trận lâu hơn ngần ấy phút thì dừng
    max_minutes: float = 0               # chạy quá ngần ấy phút thì dừng trước trận kế tiếp (0 = không giới hạn)
    stop_hotkey: str = 'f8'
    theme: str = 'light'                 # màu nền giao diện: 'light' / 'dark'
    window_size: tuple = DEFAULT_SIZE    # cỡ cửa sổ game chọn trong ô Size (một trong WINDOW_SIZES)
    pin_game: bool = False               # ghim cửa sổ game lên trên cùng
    tap_delay: bool = False              # nhịp click ngẫu nhiên
    tap_offset: bool = False             # vị trí click ngẫu nhiên
    auto_restore: bool = False           # game bị thu nhỏ: tự mở lại (tắt: chờ người dùng mở lại)
    auto_always_on: bool = False         # luôn bật AUTO (trên Ready và trong trận)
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
    x0, y0, x1, y1 = shift_reg(STAGE_TITLE_REGION, layout(img)[0], img.shape[1])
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
        self.waiting = False        # đang chờ người dùng (cửa sổ game thu nhỏ hoặc màn Story Team)
        self.waiting_reason = ''    # 'minimized' / 'story_team'
        self._shift = 0.0           # thời gian chờ chưa bù vào các mốc giờ của vòng lặp
        self.started = None
        self._diag_buf = DiagBuffer(RECENT_FRAMES, RECENT_EVERY)
        self._recent = self._diag_buf.recent     # (thời điểm, ảnh JPEG) ~15 giây gần nhất
        self._slow_logged_at = 0.0
        os.makedirs(LOGS, exist_ok=True)
        # Mỗi lần chạy một file log (đóng cửa sổ tool vẫn còn để xem lại)
        self.run_id = f'{datetime.now():%Y%m%d_%H%M%S}'
        self.logfile = os.path.join(LOGS, f'run_{self.run_id}.log')
        self._logfile = None

    # --- tiện ích
    def _write_log(self, text):
        try:
            if self._logfile is not None:
                self._logfile.write(text)
            else:
                with open(self.logfile, 'a', encoding='utf-8') as f:
                    f.write(text)
        except OSError:
            pass

    def log(self, msg, level='info'):
        line = f'{datetime.now():%H:%M:%S} {msg}'
        self._write_log(line + ('' if level == 'info' else f'  [{level}]') + '\n')
        self.on_log(line, level)

    def trace(self, msg):
        """Mốc thời gian chi tiết (tới mili giây) chỉ ghi vào file log, để đo và tối ưu thời gian chờ."""
        self._write_log(f'{datetime.now():%H:%M:%S.%f}'[:-3] + f' {msg}  [trace]\n')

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
        self._diag_buf.remember(img)

    def dump_recent(self):
        """Dừng vì lỗi: lưu ~15 giây khung hình ngay trước đó vào logs/diag/run_*/. Trả về thư mục (None nếu không
        có ảnh)."""
        return self._diag_buf.dump(os.path.join(DIAG, f'run_{self.run_id}'), DIAG, DIAG_KEEP_RUNS)

    def check_stop(self):
        if self.stopping:
            raise StopRequested()

    def save_debug(self, img, tag):
        path = os.path.join(LOGS, f'{datetime.now():%Y%m%d_%H%M%S}_{tag}.png')
        if img is not None:
            imwrite(path, img)
            raw = getattr(self.win, 'last_raw', None)
            if raw is not None and raw.shape[:2] != img.shape[:2]:
                imwrite(path[:-4] + '_raw.png', raw)
            try:
                fh, fw = img.shape[:2]
                raw_part = f' raw={raw.shape[1]}x{raw.shape[0]}' if raw is not None else ''
                scores = self.vision.diagnose(img) if getattr(self, 'vision', None) else ''
                self.log(f'[diag] {tag} frame={fw}x{fh}{raw_part}' + (f' {scores}' if scores else ''))
            except Exception:
                pass
        return path

    def wait_restored(self):
        """Cửa sổ game bị thu nhỏ: chờ tới khi được mở lại (không giới hạn, F8 / Dừng vẫn dừng được). Thời gian chờ
        tính như tạm dừng: không vào thời gian chạy, giới hạn phút, giới hạn một trận."""
        self.waiting, self.waiting_reason, self.pause_start = True, 'minimized', time.time()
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
            self.waiting, self.waiting_reason, self.pause_start = False, '', None
            self.on_update(self)
        self.log(t('log_restored'))
        self._stop.wait(1.0)            # game vẽ lại khung hình sau khi được mở lại

    def wait_story_team(self):
        """Màn Story Team cần người dùng tự xếp tướng: chờ kèm báo động trên app (âm thanh + nháy taskbar) tới khi
        người dùng tự bấm Start Quest hoặc chuyển màn khác (không bấm Start Quest hộ phòng xếp nhầm).
        Không tính thời gian chờ vào thời gian chạy."""
        self.waiting, self.waiting_reason, self.pause_start = True, 'story_team', time.time()
        self.log(t('log_story_team_wait'), 'warn')
        self.on_update(self)
        left_since = None
        try:
            while True:
                self.check_stop()
                if not self.win.alive():
                    raise BotError(t('err_game_closed'))
                if not self.win.minimized():
                    im = self.win.capture()
                    now = self.vision.screen(im) if im is not None else None
                    if im is not None and now != 'story_team':
                        if now in ('skip', 'story_skip', 'clear', 'result', 'stage', 'try_again'):
                            break
                        left_since = left_since or time.time()
                        if time.time() - left_since >= STORY_TEAM_LEFT_HOLD:
                            break
                    else:
                        left_since = None
                time.sleep(0.25)
        finally:
            waited = time.time() - self.pause_start
            self.paused_secs += waited
            self._shift += waited
            self.waiting, self.waiting_reason, self.pause_start = False, '', None
            self.on_update(self)
        self.log(t('log_story_team_resumed'))
        return self.vision.screen(self.grab())

    def ensure_ready_auto(self, img):
        """Tuỳ chọn Luôn bật AUTO: công tắc AUTO trên màn Ready đang tắt thì tự bấm bật lên."""
        v = self.vision
        pt = v.ready_auto_point(img)
        if pt is None:
            raise BotError(t('err_ready_auto_stuck') + t('image', path=self.save_debug(img, 'ready_auto_off')))
        for _ in range(2):
            self.pause(SETTLE_DEFAULT)
            if not self.click(pt, lambda im: v.screen(im) == 'ready' and v.auto_check(im) == 'off',
                              'AUTO', strict=False, spread=READY_AUTO_SPREAD):
                return
            if self.wait_for(lambda im: v.auto_check(im) == 'on', 2.0) is not None:
                self.log(t('log_ready_auto_on'))
                return
        raise BotError(t('err_ready_auto_stuck') + t('image', path=self.save_debug(self.grab(), 'ready_auto_off')))

    def _story_team_ready(self, img):
        """Xác nhận Story Team đã đủ tướng (không còn ô vàng nháy, Start Quest sáng) qua 2 khung hình cách 0.25s."""
        if self.vision.ready_state(img) != 'ready' or self.vision.story_team_has_empty(img):
            return False
        self._stop.wait(0.25)
        im2 = self.grab()
        return (self.vision.screen(im2) == 'story_team'
                and self.vision.ready_state(im2) == 'ready'
                and not self.vision.story_team_has_empty(im2))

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
            t0 = time.perf_counter()
            img = self.win.capture()
            dt_ms = (time.perf_counter() - t0) * 1000.0
            if dt_ms > 500.0:
                now = time.monotonic()
                if now - self._slow_logged_at >= 5.0:
                    self._slow_logged_at = now
                    self.trace(f'[slow] capture={dt_ms:.0f}ms')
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
            time.sleep(0.03)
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

    def nap(self, interval):
        """Nghỉ giữa hai lần chụp trong wait_for. Giả lập (ADB): lần chụp vừa rồi (screencap 0.15-0.45 s) đã là một phần
        quãng chờ, chỉ nghỉ phần `interval` còn thiếu (như Secret Shop); cửa sổ Steam: nghỉ đủ `interval`."""
        if self.adb:
            interval -= getattr(self.win, 'last_capture_ms', 0.0) / 1000.0
            if interval <= 0:
                return
        time.sleep(interval)

    def wait_for(self, cond, timeout, interval=0.1):
        deadline = time.time() + timeout
        while True:
            img = self.grab()
            if cond(img):
                return img
            if time.time() > deadline:
                return None
            self.nap(interval)

    def leif_limit_reached(self):
        return self.cfg.max_leif > 0 and self.leif_used >= self.cfg.max_leif

    def leif_text(self):
        return f'{self.leif_used}/{self.cfg.max_leif}' if self.cfg.max_leif > 0 else str(self.leif_used)

    @staticmethod
    def _pt(point, anchor, img):
        return shift_pt(point, layout(img)[{'L': 0, 'C': 1, 'R': 2}[anchor]])

    # --- các bước
    def handle_energy_popup(self, img):
        """Popup Purchase Energy (bấm Start khi thiếu Energy). Trả về True nếu đã mua bằng Leif."""
        v = self.vision
        is_popup = v.is_energy_popup
        cancel_pt = self._pt(PE_CANCEL, 'C', img)
        leif_pt = self._pt(PE_LEIF_OPTION, 'C', img)
        buy_pt = self._pt(PE_BUY, 'C', img)
        allowed = self.cfg.buy_energy_with_leif and not self.leif_limit_reached()
        if not allowed:
            self.click(cancel_pt, is_popup, 'Cancel')
            self.wait_for(lambda im: not is_popup(im), 5.0)
            raise Finished(t('done_no_energy_limit', used=self.leif_text()) if self.cfg.buy_energy_with_leif
                           else t('done_no_energy_off'))
        info = v.energy_popup(img)
        if not info.layout_ok:
            self.click(cancel_pt, is_popup, 'Cancel')
            raise BotError(t('err_popup_layout') + t('image', path=self.save_debug(img, 'energy_popup_layout')))
        if not info.leif_selected:
            self.click(leif_pt, lambda im: is_popup(im) and v.energy_popup(im).layout_ok, t('what_leif'))
            img = self.wait_for(lambda im: is_popup(im) and v.energy_popup(im).leif_selected, 3.0)
            if img is None:
                self.click(cancel_pt, is_popup, 'Cancel')
                raise BotError(t('err_leif_select'))
        # Kiểm tra lại ngay trước khi bấm Buy: popup vẫn mở và đang chọn Leif (không bao giờ mua bằng Skystone)
        self.pause(SETTLE_DEFAULT)
        self.click(buy_pt, lambda im: is_popup(im) and v.energy_popup(im).leif_selected, 'Buy')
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
            im = self.grab()
            if state != 'covered' and self.vision.is_screen(im, state):
                since = None
                time.sleep(0.05 if self.adb else 0.03)
                continue
            now = self.vision.screen(im)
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

    def act(self, point, state, what, spread=TAP_OFFSET, settle=None):
        """Bấm nút của màn `state` rồi chờ màn đó biến mất; vẫn còn thì bấm lại 1 lần, rồi dừng. `settle`: số giây chờ
        trước cú bấm đầu (mặc định theo SETTLE / SETTLE_DEFAULT)."""
        is_state = lambda im: self.vision.is_screen(im, state)
        # Nút vừa hiện có thể chưa nhận cú bấm (25/11: Confirm bấm ngay khi màn MVP hiện thì không có tác dụng)
        self.pause(SETTLE.get(state, SETTLE_DEFAULT) if settle is None else settle)
        for attempt in range(ACT_ATTEMPTS):
            seen_dt = f' (+{time.time() - self._screen_at:.2f}s)' if self._screen_at else ''
            if not self.click(point, is_state, f'{what}{seen_dt}', strict=False, spread=spread):
                return                              # màn hình đã tự đổi: để vòng lặp xem lại
            retry = ACT_RETRY if self.adb else ACT_RETRY_STATE.get(state, ACT_RETRY)
            if self.left_state(state, retry, hold=GONE_HOLD_STATE.get(state, GONE_HOLD)):
                return
            self.trace(f'{state}: no change after {retry} s, retry')
        raise BotError(t('err_stuck', what=what, n=ACT_ATTEMPTS)
                       + t('image', path=self.save_debug(self.grab(), 'stuck')))

    def pass_clear(self, img):
        """Màn CLEAR: chạm vào vùng trống tới khi qua màn."""
        is_clear = lambda im: self.vision.screen(im) == 'clear'
        clear_pt = self._pt(CLEAR_TAP, 'C', img)
        for i in range(CLEAR_TAPS):
            if self.wait_for(lambda im: not is_clear(im), CLEAR_FIRST if i == 0 else CLEAR_DELAY) is not None:
                return
            self.pause(0)
            self.click(clear_pt, is_clear, t('what_clear'), strict=False)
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
        next_pt = self._pt(NEXT_STAGE_BTN, 'L', img)
        for _ in range(2):
            if not self.click(next_pt, is_stage, 'Next stage', strict=False, spread=NEXT_STAGE_SPREAD):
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
        if first == 'inventory_full':
            raise BotError(t('err_inventory_full') + t('image', path=self.save_debug(img, 'inventory_full')))
        if first not in ('ready', 'story_team', 'try_again', 'supporter', 'stage', 'quick', 'energy_popup', 'tap_close', 'friend',
                         'connection_unlocked', 'result', 'clear_portal_popup', 'clear_portal', 'friendly_dir'):
            raise BotError(t('err_not_ready') + t('image', path=self.save_debug(img, 'not_ready')))
        if first == 'ready' and v.auto_check(img) == 'off' and not self.cfg.auto_always_on:
            if self.wait_for(lambda im: v.screen(im) != 'ready' or v.auto_check(im) != 'off', AUTO_CONFIRM) is None:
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
        battle_auto_at, battle_auto_streak = 0.0, 0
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
            if s != 'covered':
                covered_since = None
            if conn_since and s not in (None, 'covered', 'connection'):
                conn_since = None
                self.log(t('log_reconnected'))
            if s is not None or conn_since:
                ref, still_since = None, time.time()
            if s == 'connection':
                if not conn_since:
                    conn_since = time.time()
                    self.log(t('log_connection_lost'), 'warn')
                if time.time() - conn_since > CONNECTION_WAIT:
                    raise BotError(t('err_connection', secs=f'{CONNECTION_WAIT:.0f}')
                                   + t('image', path=self.save_debug(img, 'connection')))
                if time.time() - conn_tapped > CONNECTION_RETAP:
                    self.click(self._pt(CONNECTION_TAP, 'C', img), v.is_connection_error, t('what_reconnect'), strict=False)
                    conn_tapped = time.time()
            elif s == 'energy_popup':
                self.handle_energy_popup(img)
            elif s == 'inventory_full':
                raise BotError(t('err_inventory_full') + t('image', path=self.save_debug(img, 'inventory_full')))
            elif s == 'connection_unlocked':
                self.log(t('log_connection_unlocked'))
                self.act(self._pt(CONN_UNLOCK_OK, 'C', img), 'connection_unlocked', 'OK')
            elif s == 'story_team':
                if self._story_team_ready(img):
                    if self.done():
                        raise Finished(t('done_story_runs' if story_mode else 'done_runs', runs=self.runs_done))
                    if self.time_up():
                        raise Finished(t('done_story_time' if story_mode else 'done_time',
                                         mins=f'{self.cfg.max_minutes:g}', runs=self.runs_done))
                    if self.pause_point():
                        ref, still_since, known_at = None, time.time(), time.time()
                        continue
                    self.log(t('log_story_team_full'))
                    self.act(self._pt(START_BTN, 'R', img), 'story_team', 'Start')
                    in_battle, battle_started, clear_seen = True, time.time(), False
                    self.log(t('log_started', n=self.runs_done + 1, total=self.total_text()))
                else:
                    now = self.wait_story_team()
                    if now in (None, 'skip', 'story_skip', 'clear', 'result'):
                        in_battle, battle_started, clear_seen = True, time.time(), (now in ('clear', 'result'))
                ref, still_since, known_at = None, time.time(), time.time()
            elif s == 'tap_close':
                self.close_popups()
            elif s == 'skip':
                self.log(t('log_skip_button'))
                self.act(v.skip_point(img), 'skip', 'Skip', spread=STORY_SPREAD)
            elif s == 'story_skip':
                self.act(self._pt(SKIP_CONFIRM, 'C', img), 'story_skip', 'Confirm')
                if story_mode and stage_entered and not in_battle:
                    story_skipped = True
            elif s == 'friend':
                self.log(t('log_friend_cancel'))
                self.act(self._pt(FRIEND_CANCEL, 'C', img), 'friend', 'Cancel')
            elif s == 'clear_portal_popup':
                self.log(t('log_stop_exploring'))
                self.act(self._pt(STOP_EXPLORING_BTN, 'C', img), 'clear_portal_popup', 'Stop Exploring')
            elif s == 'clear_portal':
                self.log(t('log_clear_portal'))
                self.act(self._pt(CLEAR_PORTAL_TAP, 'C', img), 'clear_portal', 'Clear Portal', spread=FRIENDLY_DIR_SPREAD)
            elif s == 'friendly_dir':
                hit = v.friendly_dir(img)
                if hit:
                    d, pt, _ = hit
                    self.log(t('log_friendly_dir', dir=d))
                    self.act(pt, 'friendly_dir', f'Direction {d}', spread=FRIENDLY_DIR_SPREAD)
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
                        if not self.cfg.auto_always_on:
                            if self.wait_for(
                                lambda im: v.screen(im) != 'ready' or v.auto_check(im) != 'off', AUTO_CONFIRM
                            ) is None:
                                raise BotError(t('err_auto_off'))
                            continue
                        self.ensure_ready_auto(img)
                        continue
                    if auto == 'no_supporter' and not warned_no_supporter:
                        warned_no_supporter = True
                        self.log(t('warn_no_supporter'), 'warn')
                    self.act(self._pt(START_BTN, 'R', img), 'ready', 'Start')
                    in_battle, battle_started, clear_seen = True, time.time(), False
                    self.log(t('log_started', n=self.runs_done + 1, total=self.total_text()))
                elif s == 'try_again':
                    if story_mode:
                        self.act(self._pt(LEAVE_BTN, 'L', img), 'try_again', 'Leave')
                    else:
                        self.act(self._pt(TRY_AGAIN, 'R', img), 'try_again', 'Try again')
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
                    self.act(self._pt(STAGE_READY, 'R', img), 'stage', 'Ready')
                    stage_entered, story_skipped = True, False
                elif s == 'quick':
                    self.log(t('log_quick_off'))
                    self.act(self._pt(QUICK_TOGGLE, 'R', img), 'quick', 'Quick Battling', spread=QUICK_SPREAD)
                else:
                    self.act(self._pt(SELECT_TEAM, 'R', img), 'supporter', 'Select Team')
            elif s == 'clear':
                clear_seen = True
                self.pass_clear(img)
            elif s == 'result':
                if in_battle:
                    in_battle = False
                    self.runs_done += 1
                    if story_mode:
                        need_next, stage_entered, story_skipped = True, False, False
                    self.log(t('log_won', n=self.runs_done, total=self.total_text(),
                               secs=f'{time.time() - battle_started:.0f}'), 'win')
                    self.on_update(self)
                # Confirm dẫn về màn chọn bàn (Cốt truyện / trận cuối) nhận cú bấm muộn hơn sang Try again
                to_stage = story_mode or self.done()
                self.act(self._pt(RESULT_CONFIRM, 'R', img), 'result', 'Confirm',
                         settle=SETTLE_RESULT_TO_STAGE if to_stage else None)
            elif s == 'covered':
                covered_since = covered_since or time.time()
                if time.time() - covered_since > UNKNOWN_POPUP_WAIT:
                    raise BotError(t('err_unknown_popup') + t('image', path=self.save_debug(img, 'unknown_popup')))
            elif conn_since:                    # vòng xoay chờ server giữa hai lần game báo mất kết nối
                if time.time() - conn_since > CONNECTION_WAIT:
                    raise BotError(t('err_connection', secs=f'{CONNECTION_WAIT:.0f}')
                                   + t('image', path=self.save_debug(img, 'connection')))
            else:
                small = small_gray(img)
                if ref is None or np.abs(small - ref).mean() > STILL_DIFF:
                    ref, still_since = small, time.time()
                if time.time() - still_since > STATIC_LIMIT:
                    raise BotError(t('err_static', secs=f'{STATIC_LIMIT:.0f}')
                                   + t('image', path=self.save_debug(img, 'unknown_screen')))
                if not in_battle and time.time() - known_at > UNKNOWN_LIMIT:
                    raise BotError(t('err_unknown_screen', secs=f'{UNKNOWN_LIMIT:.0f}')
                                   + t('image', path=self.save_debug(img, 'unknown_screen')))
                if in_battle and self.cfg.auto_always_on and time.time() - battle_auto_at >= BATTLE_AUTO_EVERY:
                    battle_auto_at = time.time()
                    pt = v.battle_auto_off_point(img)
                    if pt is not None:
                        battle_auto_streak += 1
                        if battle_auto_streak >= 2:
                            if self.click(pt, lambda im: v.battle_auto_off_point(im) is not None,
                                          'AUTO', strict=False, spread=BATTLE_AUTO_SPREAD):
                                self.log(t('log_battle_auto_on'))
                            battle_auto_streak = 0
                    else:
                        battle_auto_streak = 0
                if in_battle and time.time() - battle_started > self.cfg.battle_timeout_min * 60:
                    raise BotError(t('err_battle_timeout', mins=f'{self.cfg.battle_timeout_min:g}')
                                   + t('image', path=self.save_debug(img, 'battle_timeout')))
            if s is not None:
                battle_auto_streak = 0
            if s is None or s in ('covered', 'connection'):
                self._stop.wait(BATTLE_SLEEP if in_battle and s is None else LOOP_SLEEP)    # chỉ nghỉ khi chưa hành động; xong hành động thì xem màn kế tiếp ngay

    def _run(self):
        keep_awake(True)
        self.started = datetime.now()
        failed = False
        try:
            try:
                self._logfile = open(self.logfile, 'a', encoding='utf-8', buffering=1)
            except OSError:
                self._logfile = None
            prepare_emulator(self.win, self.cfg.auto_restore, self.log, t, restore_emulator, 'log_auto_restored')
            try:
                self.trace(f'start window={self.win.content_width()}px mode={self.cfg.mode} runs={self.cfg.runs} '
                           f'max_min={self.cfg.max_minutes} tap_delay={self.cfg.tap_delay} tap_offset={self.cfg.tap_offset}')
            except Exception:
                pass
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
            if self._logfile is not None:
                try:
                    self._logfile.close()
                except OSError:
                    pass
                self._logfile = None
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

    ready, popup, other = load('epic_seven_1.0.1053', 'ready_story_background_battling_cleared_960x540.png'), \
        load('epic_seven_1.0.1053', 'insufficient_energy_960x540.png'), \
        load('epic_seven_1.0.1053', 'stage_info_story_scroll_cleared_960x540.png')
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
    # Ảnh đang đánh / di chuyển trong epic_seven_1.0.1053: không được nhận nhầm thành màn nút bấm
    battle_imgs = ('battle_auto_on_960x540.png', 'battle_auto_off_960x540.png',
                   'battle_repeat_1920x1080.png', 'explore_friendly_stage_auto_on_1920x1080.png')
    wrong = [f'{n}: {v.screen(load("epic_seven_1.0.1053", n))}' for n in battle_imgs
             if v.screen(load('epic_seven_1.0.1053', n)) is not None]
    checks['battle: none recognized'] = not wrong
    for w in wrong:
        print('  wrong battle frame', w)
    # Popup thật khi bấm Start lúc thiếu Energy: tiêu đề "Insufficient Energy"
    live = load('epic_seven_1.0.1053', 'insufficient_energy_960x540.png')
    checks['insufficient: is_energy_popup'] = v.is_energy_popup(live)
    checks['insufficient: leif_selected'] = v.energy_popup(live).leif_selected
    # Màn thông tin bàn và Select Supporter trên ảnh gốc 960x540
    st_info = load('epic_seven_1.0.1053', 'stage_info_story_background_battling_cleared_960x540.png')
    checks['stage info: stage'] = v.screen(st_info) == 'stage'
    sup = load('epic_seven_1.0.1053', 'select_supporter_story_background_battling_cleared_960x540.png')
    checks['supporter: screen'] = v.screen(sup) == 'supporter'
    checks['supporter: is_screen'] = v.is_screen(sup, 'supporter')
    # Bản ghi vào màn xếp đội từ màn thông tin bàn đánh (25/11) - tuỳ chọn nếu có ảnh cũ
    rec2 = os.path.join(CALIB, 'record_20261125_162412')
    want2 = {1: 'stage', 2: 'stage', 3: None, 4: 'supporter', 5: 'supporter', 7: 'ready'}
    for n, want in want2.items():
        paths = glob.glob(os.path.join(rec2, f'{n:04d}_*.png'))
        if paths:
            checks[f'stage record frame {n}: {want}'] = v.screen(load_frame(paths[0])) == want
    # Popup "Friend" mời kết bạn với supporter (25/11): nhận là 'friend', không nhầm với popup mua Energy (cũng Cancel)
    friend = load('epic_seven_1.0.1053', 'friend_request_960x540.png')
    checks['friend popup: friend'] = v.screen(friend) == 'friend'
    checks['energy popup: not friend'] = v.screen(popup) == 'energy_popup'
    # Màn xếp đội ở chế độ Quick Battling (25/11): nhận là 'quick', không phải 'ready' / màn lạ
    quick = load('epic_seven_1.0.1053', 'quick_battling_960x540.png')
    checks['quick battling: quick'] = v.screen(quick) == 'quick'
    checks['normal ready: not quick'] = v.screen(ready) == 'ready'
    # Bàn Hard (15/12): ô chọn độ khó đẩy công tắc AUTO xuống thấp hơn
    hard = load('epic_seven_1.0.1053', 'ready_hard_auto_on_960x540.png')
    checks['hard stage: ready'] = v.screen(hard) == 'ready'
    checks['hard stage: auto on'] = v.auto_check(hard) == 'on'
    # Màn CLEAR Hunt (không có Stage Mission): chữ CLEAR nhỏ hơn, nằm cao hơn
    checks['hunt: clear'] = v.screen(load('epic_seven_1.0.1053', 'clear_hunt_1920x1080.png')) == 'clear'
    # Cảnh truyện giữa lúc auto + popup xác nhận bỏ qua; popup không được nhầm với dải mất kết nối
    story = 'epic_seven_1.0.1053'
    scene = load(story, 'story_dialog_skip_960x540.png')
    checks['story scene: skip button'] = v.screen(scene) == 'skip'
    point = v.skip_point(scene)
    checks['skip button: point on the button'] = point is not None and abs(point[0] - 916) <= 6
    checks['skip popup: story_skip'] = v.screen(load(story, 'skip_popup_story_960x540.png')) == 'story_skip'
    # Màn thông tin bàn Episode 3 nền tối: thêm nút Trust Level bên trái 2 nút vuông
    checks['dark stage info: stage'] = v.screen(
        load('epic_seven_1.0.1053', 'stage_info_dark_960x540.png')) == 'stage'
    # Màn Ready chưa chọn supporter: không có công tắc AUTO -> vẫn chạy được
    nosup = load('epic_seven_1.0.1053', 'ready_no_supporter_960x540.png')
    checks['no supporter: ready'] = v.screen(nosup) == 'ready'
    checks['no supporter: auto_check'] = v.auto_check(nosup) == 'no_supporter'
    checks['with supporter: auto on'] = v.auto_check(ready) == 'on'
    # Popup "Hero Friendship Level Increase" đè lên màn MVP (25/11): phải nhận là 'tap_close', không phải màn MVP
    pop = load('epic_seven_1.0.1053', 'friendship_level_up_960x540.png')
    checks['friendship popup: tap_close'] = v.screen(pop) == 'tap_close'
    checks['friendship popup: point on text'] = (v.tap_close_point(pop) or (0, 0))[0] in range(536, 602)
    # Bàn cốt truyện chưa qua lần đầu: nút "Start Quest" viền vàng thay cho "Start"
    sq = load('epic_seven_1.0.1053', 'ready_start_quest_story_boss_uncleared_960x540.png')
    checks['start quest: ready'] = v.screen(sq) == 'ready'
    checks['start quest: auto on'] = v.auto_check(sq) == 'on'
    # Bàn View Story + các màn Friendly Stage
    for fname in ('stage_info_story_scroll_cleared_960x540.png', 'stage_info_story_scroll_uncleared_960x540.png'):
        checks[f'view story ({fname[:31]}): stage'] = v.screen(load('epic_seven_1.0.1053', fname)) == 'stage'
    for fname in ('friendly_stage_junction_3way_960x540.png', 'friendly_stage_junction_4way_960x540.png'):
        im_fs = load('epic_seven_1.0.1053', fname)
        d_fs = v.friendly_dir(im_fs)
        checks[f'{fname[:28]}: friendly_dir'] = v.screen(im_fs) == 'friendly_dir'
        checks[f'{fname[:28]}: red dir N'] = d_fs is not None and d_fs[0] == 'N' and d_fs[2] is True
    im_de = load('epic_seven_1.0.1053', 'friendly_stage_dead_end_960x540.png')
    checks['friendly dead_end: W'] = v.screen(im_de) == 'friendly_dir' and (v.friendly_dir(im_de) or (None,))[0] == 'W'
    checks['friendly clear_portal'] = v.screen(load('epic_seven_1.0.1053', 'friendly_stage_clear_portal_960x540.png')) == 'clear_portal'
    checks['friendly clear_portal_popup'] = v.screen(
        load('epic_seven_1.0.1053', 'friendly_stage_stop_exploring_popup_960x540.png')) == 'clear_portal_popup'
    checks['friendly clear'] = v.screen(load('epic_seven_1.0.1053', 'clear_friendly_stage_960x540.png')) == 'clear'
    # Hunt / Spirit Altar ("Supporters cannot participate."), popup chật kho, popup Connection Unlocked
    for fname in ('ready_hunt_960x540.png', 'ready_spirit_altar_960x540.png'):
        im_ns = load('epic_seven_1.0.1053', fname)
        checks[f'{fname[:-12]}: ready'] = v.screen(im_ns) == 'ready'
        checks[f'{fname[:-12]}: no_supporter'] = v.auto_check(im_ns) == 'no_supporter'
    for fname in ('ready_insufficient_hero_inventory_960x540.png', 'ready_insufficient_artifact_inventory_960x540.png'):
        checks[f'{fname[:-12]}: inventory_full'] = v.screen(load('epic_seven_1.0.1053', fname)) == 'inventory_full'
    checks['connection unlocked'] = v.screen(
        load('epic_seven_1.0.1053', 'connection_unlocked_960x540.png')) == 'connection_unlocked'
    st_im = load('epic_seven_1.0.1053', 'ready_story_team_960x540.png')
    checks['story team'] = v.screen(st_im) == 'story_team' and v.story_team_has_empty(st_im)
    checks['battle auto off'] = v.battle_auto_off_point(load('epic_seven_1.0.1053', 'battle_auto_off_960x540.png')) is not None
    checks['battle auto on: not off'] = v.battle_auto_off_point(load('epic_seven_1.0.1053', 'battle_auto_on_960x540.png')) is None
    checks['ready auto point'] = v.ready_auto_point(ready) == (642, 406)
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
