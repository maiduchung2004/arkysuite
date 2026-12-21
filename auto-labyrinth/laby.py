"""Auto Labyrinth - engine tự đi Labyrinth của Epic Seven (Steam và giả lập Android qua ADB).

Bản phát hành đầu (SPEC_AUTO_LABYRINTH.md §0, chốt 19/12): chỉ Tirel Castle in Chaos, Area 1 (Hall of Silence), theo
tuyến Follow guide (routes.py), nhãn "Work in progress".
- Bắt đầu ở màn chọn Area (Select Team) hoặc màn xếp đội (Start); đọc tên mê cung + tên Area bằng Windows OCR, sai thì
  dừng trước mọi cú bấm. Popup Auto Assign: không bấm gì, chờ người chơi tự xếp đội.
- Trong mê cung: bật Auto, để game tự đi; chỉ ra tay ở ngã rẽ: so bộ nút hướng với bước kế của tuyến rồi bấm hướng
  của bước đó. Bộ nút lạ = dừng. Bước nói chuyện (Aither): bấm bong bóng "..." tối đa 3 lần rồi đi tiếp.
- Trận đánh: Auto luôn bật. Cảnh truyện: Skip rồi Confirm. Skip Tutorial: bấm; popup xác nhận lạ thì dừng.
- Hết tuyến: trận boss -> truyện -> phòng Clear Portal: bấm cổng -> Stop Exploring -> CLEAR (phải có dấu tích
  "Clear Area 1") -> MVP Confirm -> màn chọn Area thì xong.
- Thua lần đầu (nút Retry có ô "Free"): Retry, Confirm chỉ khi popup còn chữ "Free"; rồi mở minimap, bấm cột mốc cửa
  ra Area 2 (chỉ khi đã tới: cột mốc trắng), Confirm Waypoint, bấm Clear Portal -> Stop Exploring -> CLEAR -> MVP -> về
  màn chọn Area thì dừng. Cột mốc Area 2 còn xám (chưa tới) / bị nút hướng đè: dừng, không bấm. Retry không có "Free"
  (giá Skystone) hoặc đã Retry một lần: không bao giờ bấm Retry, chỉ bấm Leave.

- Mọi tọa độ tính trên khung chuẩn 960x540 (shared/base_frame.py). Ảnh giả lập rộng hơn 16:9 giữ cao 540; vùng tìm và
  điểm bấm dời theo nhóm neo trái / giữa / phải (shared/base_layout.layout). Steam luôn 16:9 nên không dời.
- Steam: chụp PrintWindow, bấm PostMessage. Giả lập: ADB (EmuWindow); chỉ có bấm, không giữ / kéo / bấm đúp.
- Nguyên tắc an toàn: chỉ bấm khi nhận ra đúng màn hình trên ảnh chụp ngay trước cú bấm; màn hình / popup lạ thì dừng.
"""
from __future__ import annotations

import base64
import collections
import csv
import ctypes
import glob
import json
import os
from pathlib import PureWindowsPath
import random
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import asdict, dataclass
from datetime import datetime

import cv2
import numpy as np
import pywintypes
import win32api
import win32con
import win32gui
import win32process
import win32ui

ROOT = os.path.dirname(os.path.abspath(__file__))
SHARED = os.path.join(os.path.dirname(ROOT), 'shared')
if SHARED not in sys.path:
    sys.path.append(SHARED)

from adb_game import restore_emulator                                    # noqa: E402
from base_frame import BASE_H, BASE_W                                     # noqa: E402
from base_layout import BaseEmuWindow, layout, shift_pt, shift_reg        # noqa: E402
from bot_base import prepare_emulator                                     # noqa: E402
from steam_window import CONNECTION_TAP, connection_error                 # noqa: E402
from usage_stats import RETRY_COOLDOWN as ACTIVITY_RETRY                  # noqa: E402  báo mốc thống kê lại sau 15 phút

from i18n import t                                                        # noqa: E402
import routes                                                             # noqa: E402

ASSETS = os.path.join(ROOT, 'assets')
DATA = os.environ.get('ARKYSUITE_DATA') or os.path.join(
    os.environ.get('LOCALAPPDATA') or os.path.expanduser('~'), 'Arkysuite', 'auto-labyrinth')
LOGS = os.path.join(DATA, 'logs')
CAPTURES = os.path.join(DATA, 'captures')
SETTINGS = os.path.join(DATA, 'settings.json')

# Stable persisted IDs for the top-level list (app.py). The first release only runs 'tirel' (Settings forces it).
LABYRINTH_CHOICES = {
    'tirel': 'Tirel Castle in Chaos',
    'great_farche': 'Great Farche Labyrinth',
    'nixied': "Nixied's Sanctum",
    'malicus': "Malicus's Consciousness",
    'royal_azmakalis': 'Royal Capital Azmakalis',
}
RELEASE_LABYRINTH = 'tirel'
RELEASE_AREA = 1
AREA_NAME = 'Hall of Silence'

# ---------------------------------------------------------------- Bố cục (khung chuẩn 960x540)
# Đo 19/12 trên ảnh gốc 960x540 trong calib/epic_seven_1.0.1053 (BlueStacks, tài khoản test) và e7-tools/calib/
# game_common; mỗi vùng / điểm bấm kiểm ở cả 15 cỡ (tests/test_loop_fake.py, FrameLayoutTests). Mỗi hằng là
# (vùng hoặc điểm, nhóm neo): 'L' mép trái, 'C' giữa, 'R' mép phải. Ô mẫu (cắt từ ảnh 960x540) ghi ở chú thích.
ANCHORS = {'L': 0, 'C': 1, 'R': 2}
# Tên mê cung (chữ vàng) và tên Area (chữ trắng) ở khung phải; đọc bằng OCR
LABYRINTH_TITLE_REGIONS = {'area_select': ((740, 62, 900, 86), 'R'), 'team': ((690, 58, 850, 82), 'R')}
AREA_NAME_REGIONS = {'area_select': ((744, 84, 896, 110), 'R'), 'team': ((690, 88, 800, 111), 'R')}
TITLE_KEY_DIFF = 6.0                 # hai ảnh chụp cùng tên lệch trung bình dưới ngần ấy mức xám (ADB có nhiễu vài điểm)
# Màn chọn Area: nút Select Team (700-940 x 472-520), mẫu chữ (770, 485, 868, 506)
SELECT_TEAM_REGION = ((755, 472, 885, 518), 'R')
SELECT_TEAM = ((820, 496), 'R')
# Màn xếp đội: nút Start (694-940 x 472-520), mẫu chữ (800, 485, 840, 505); nhãn "Labyrinth - Team 1" (0, 55, 104, 97)
TEAM_START_REGION = ((785, 472, 855, 518), 'R')
TEAM_START = ((818, 496), 'R')
TEAM_TITLE_REGION = ((0, 45, 120, 107), 'L')
# Popup Auto Assign trên màn xếp đội (đội Labyrinth còn trống): tiêu đề (415, 150, 545, 180). Không bao giờ bấm.
AUTO_ASSIGN_REGION = ((395, 140, 565, 190), 'C')
AUTO_ASSIGN_WAIT = 600.0             # chờ người chơi tự xếp đội tối đa ngần ấy giây rồi dừng (chưa đo)
# Nút "Skip Tutorial" góc trên phải (822, 12, 920, 38)
SKIP_TUTORIAL_REGION = ((800, 0, BASE_W, 55), 'R')
TUTORIAL_CONFIRM_WAIT = 2.0          # bấm Skip Tutorial rồi mà màn lạ quá ngần ấy giây = popup xác nhận chưa biết: dừng
# Trong mê cung: bình thuốc góc dưới trái, không có ô số (30, 486, 76, 530); đồng hồ cát khi đánh (14, 44, 36, 70)
HUD_POTION_REGION = ((0, 455, 100, BASE_H), 'L')
BATTLE_GLASS_REGION = ((0, 30, 55, 85), 'L')
# Nút hướng ở ngã rẽ (neo giữa): tâm từng nút; mẫu 44x44 quanh tâm trên junction_nesw_npc_tirel
COMPASS = {'N': (97, 190), 'E': (865, 190), 'W': (97, 380), 'S': (865, 380)}
COMPASS_HALF = 22
COMPASS_PAD = 20
COMPASS_THRESHOLD = 0.6              # 15 cỡ: nút thật >= 0.81, chỗ không có nút <= 0.40
COMPASS_SPREAD = (8, 8)
# Minimap góc trên trái (chạm = mở bản đồ lớn), ô morale (90, 98, 166, 126)
MINIMAP_TAP = ((83, 47), 'L')
MORALE_REGION = ((84, 98, 170, 126), 'L')
MORALE_DIGIT_X0 = 40                 # trong vùng trên: chữ số bắt đầu từ cột này (bên trái là mặt cười, cũng màu trắng)
# Nút lều (cắm trại) góc dưới trái
TENT = ((115, 505), 'L')
# NPC: bong bóng "..." (mẫu (420, 203, 450, 227) trên Aither); bấm vào thân nhân vật, dưới bên phải bong bóng
# (bấm sát bong bóng có lần không mở hội thoại, chạy thật 19/12)
NPC_BUBBLE_REGION = ((150, 150, 820, 440), 'C')
NPC_BUBBLE_MATCH = 0.75              # 15 cỡ: Aither >= 0.80, chỗ không có bong bóng <= 0.67
NPC_TAP_DX = 40
NPC_TAP_DY = 60
NPC_NAME_REGION = ((255, 86, 440, 106), 'C')   # tên NPC trong khung lời thoại (chỉ ghi nhật ký, không bao giờ dừng)
# Nhãn "Clear Portal" trên cổng (445, 168, 512, 228); bấm vào thân cổng ngay dưới nhãn
LBL_PORTAL_REGION = ((150, 110, 820, 330), 'C')
LABEL_TAP_DY = 90
LABEL_BOB = 24        # nhãn Clear Portal nhấp nhô theo chiều dọc: lệch dọc tối đa 18 px giữa hai ảnh (13 lượt)
PORTAL_WAIT = 6.0                    # hết tuyến mà ở ngã rẽ không thấy nhãn Clear Portal ngần ấy giây: dừng
# Popup 2 nút (Camping / Clear Portal / Waypoint / Auto Assign): tiêu đề + Cancel (326-474) / Confirm (487-635) x 350-393
POPUP_TITLE_REGION = ((380, 140, 580, 195), 'C')
POPUP_CANCEL_REGION = ((300, 340, 500, 405), 'C')
POPUP_CANCEL = ((400, 371), 'C')
POPUP_CONFIRM = ((561, 371), 'C')
POPUPS = {'pop_camping': 'camping', 'pop_waypoint': 'waypoint', 'pop_portal': 'portal'}
# Chữ "Confirm" trên nút phải của popup Waypoint (530, 358, 594, 382); popup Clear Portal ghi "Stop Exploring" ở đó
POP_CONFIRM_REGION = ((505, 348, 620, 394), 'C')
# Bản đồ lớn: nút Close (700-938 x 474-520, neo phải). Mốc neo: nhãn "...Training Ground" trên dải nâu (150, 134,
# 250, 156; tìm khắp bản đồ, neo giữa); cột mốc cửa Area 2 (mẫu map_pin (262, 283, 294, 322)) ở (-70, -34) so với tâm
# nhãn. Thua thì về cổng ban đầu (Đại ca 19/12): cột mốc cổng đầu ở (+190, +149) so với cột mốc Area 2 (5 bộ bản đồ,
# mọi cỡ, lệch <= 1). Cổng đầu luôn trắng (đội xuất phát ở đó): khớp 0.72-1.00 (thấp khi đội đứng trên nó, có quầng
# sáng), cột mốc xám khớp <= 0.59, sáng <= 0.41. Tới cổng đầu thì phòng có Clear Portal như lúc thắng.
MAP_CLOSE_REGION = ((690, 465, BASE_W, 530), 'R')
MAP_CLOSE = ((817, 497), 'R')
MAP_LABEL_REGION = ((-200, 0, 680, BASE_H), 'C')
MAP_LABEL_MATCH = 0.70               # 15 cỡ: nhãn 0.80-1.00 trên bản đồ
AREA2_PIN_DX, AREA2_PIN_DY = -70, -34
START_PIN_DX, START_PIN_DY = 190, 149
START_PIN_MATCH = 0.70
PIN_SEARCH = 6                       # cột mốc phải nằm trong ngần ấy điểm ảnh quanh điểm tính từ nhãn
PIN_MATCH = 0.8
PIN_BRIGHT = 0.75
# Nút hướng vẫn vẽ đè lên bản đồ (map_junction_nw_tirel, 15 cỡ: N ở (97, 144) neo trái, khớp 0.87-0.88): cột mốc nằm
# dưới một nút hướng thì không bấm (cú bấm sẽ trúng nút hướng). Chỗ nút N luôn bị loại, kể cả lúc nút không hiện.
MAP_N_BUTTON = ((97, 144), 'L')
PIN_COVER = COMPASS_HALF + 8         # nửa nút hướng + độ lệch cú bấm (4) + biên
MAP_FAILURES = 3
# Thanh nút góc trên phải (? x2 Auto chat Pause), mẫu nét trắng (738, 8, 815, 42); nút Auto ở giữa
TOPBAR_REGION = ((728, 0, 840, 55), 'R')
TOPBAR_AT = ((738, 8), 'R')
TOPBAR_MATCH = 0.8
TOPBAR_WHITE = 185                   # so nét trắng của các nút (không so nền)
AUTO_BTN = ((845, 25), 'R')
AUTO_ICON = ((825, 5, 865, 45), 'R')
# Chỉ xét NÉT TRẮNG của biểu tượng (03/12): tỉ lệ điểm đổi giữa 2 khung cách 0.3 s là 5.7-13% khi bật, 0.0% khi tắt
AUTO_SPIN = 0.03
ENTRY_TOPBAR_WAIT = 6.0              # vừa vào mê cung: chờ thanh nút hiện tối đa ngần ấy giây rồi mới bật Auto
AUTO_CHECK_EVERY = 20.0              # đo 29/11: xem nút Auto tốn ~1 s -> mỗi 20 s
# Trong trận: nút Auto tắt (mẫu (828, 8, 862, 42) trên battle_auto_off); bật: 0.38-0.84, tắt: >= 0.94
BATTLE_AUTO_REGION = ((815, 0, 875, 55), 'R')
BATTLE_AUTO_THRESHOLD = 0.90
BATTLE_AUTO_EVERY = 1.2
BATTLE_AUTO_TAPS = 6                 # số lần bấm Auto tối đa mỗi trận
BATTLE_AUTO_SPREAD = (6, 6)
# Cắm trại (cảnh cắm trại và lời thoại neo giữa, khung chọn chủ đề neo phải)
CAMP_BACK_REGION = ((0, 0, 130, 60), 'C')           # chữ "Back" không có mũi tên (48, 12, 95, 38)
CAMP_BACK = ((55, 25), 'C')
CAMP_TOPIC_BACK = ((55, 25), 'L')                 # Back trên màn chọn chủ đề bám mép trái
CAMP_LEFT_REGION = ((380, 475, 580, 520), 'C')       # "Conversations Left" không có số (405, 485, 536, 507)
CAMP_BUBBLE_REGION = ((150, 150, 820, 440), 'C')     # bong bóng "..." (280, 275, 322, 303)
CAMP_BUBBLE_DY = 45
CAMP_TOPIC_REGION = ((610, 100, 810, 150), 'R')      # "Choose Topic" (636, 110, 786, 136)
CAMP_TOPICS = ((710, 192), (710, 298))               # tâm hai nút chủ đề (neo phải)
TOPIC_ARROW_DY = 49                  # hàng mũi tên "Morale Change" nằm dưới tâm nút chủ đề ngần ấy
TOPIC_ARROW_X = (706, 774, 841)      # mũi tên cạnh 3 chân dung (neo phải)
TOPIC_ARROW_MIN = 15                 # mũi tên cam đo được 34-43 điểm ảnh
DIALOG_MARK_REGION = ((440, 500, 520, BASE_H), 'C')  # dấu "▼" cuối lời thoại (466, 510, 494, 530)
DIALOG_TAP = ((480, 470), 'C')
# Sau khi ra: CLEAR (chạm) -> MVP (Confirm)
CLEAR_REGION = ((380, 190, 585, 245), 'C')           # chữ "CLEAR" (400, 203, 565, 233)
CLEAR_TAP = ((700, 250), 'C')
MVP_RESULTS_REGION = ((690, 465, 820, 525), 'R')     # nút "Battle Results" (700, 475, 808, 515)
MVP_CONFIRM = ((876, 495), 'R')
# Màn thua: chữ FAILED (555, 105, 685, 128); Leave (20-144 x 473-520, ngay cạnh Lobby 150-251); Retry (737-940 x 472-520)
# có ô "Free" (775, 485, 822, 507) khi miễn phí, hoặc giá Skystone khi mất tiền (15 cỡ: Free >= 0.89, giá <= 0.36)
FAILED_REGION = ((540, 95, 700, 140), 'C')
LEAVE_REGION = ((10, 465, 155, 525), 'L')            # mẫu (22, 475, 143, 515)
LEAVE = ((85, 496), 'L')
LEAVE_SPREAD = (12, 6)
RETRY_REGION = ((840, 475, 925, 518), 'R')           # chữ "Retry" (855, 483, 905, 508)
RETRY_BOX = ((737, 472, 940, 520), 'R')              # cả nút Retry: không bao giờ bấm vào đây khi không có "Free"
RETRY_FREE_REGION = ((755, 478, 830, 514), 'R')
RETRY = ((880, 496), 'R')
RETRY_SPREAD = (15, 8)
# Bấm Retry -> popup "Retry" (Cancel 318-436, Confirm 442-640 x 370-416); nút Confirm ghi "Free" (488, 384, 526, 404)
RETRY_TITLE_REGION = ((420, 100, 540, 155), 'C')     # "Retry" (450, 113, 510, 142)
RETRY_POP_CANCEL_REGION = ((305, 362, 450, 422), 'C')  # (322, 372, 432, 412)
RETRY_POP_FREE_REGION = ((470, 375, 545, 412), 'C')
RETRY_POP_CONFIRM = ((592, 393), 'C')
RETRY_POP_CONFIRM_SPREAD = (20, 6)
RETRY_POP_CANCEL = ((377, 392), 'C')
RETRY_POP_CANCEL_SPREAD = (10, 6)    # Confirm bắt đầu cách 25 px bên phải
# Chung với Auto Repeat Battle (ảnh e7-tools/calib/game_common)
TAP_CLOSE_REGION = ((250, 120, 720, 530), 'C')       # "Tap to close" (436, 424, 522, 442)
SKIP_CORNER_REGION = ((636, 0, BASE_W, 90), 'R')     # "Skip >" (890, 18, 945, 40); trên "Skip Tutorial" chỉ 0.48
STORY_SPREAD = (8, 6)
SKIP_TEXT_REGION = ((310, 215, 650, 270), 'C')       # (345, 230, 615, 255)
SKIP_BUTTONS_REGION = ((300, 310, 660, 380), 'C')    # (325, 322, 635, 368)
SKIP_CONFIRM = ((560, 345), 'C')
CONNECTION_RETAP = 3.0
CONNECTION_WAIT = 120.0

SCREEN_THRESHOLD = 0.75
COVERED_BRIGHT = 0.7
ACTION_TIMEOUT = 8.0
ACT_RETRY = 2.5
ACT_ATTEMPTS = 3
TEAM_ENTRY_TIMEOUT = 15.0
TITLE_REREAD = 3.0          # tên mê cung / Khu chưa đọc được (dải chat che tiêu đề): đọc lại trên ảnh mới ngần ấy giây
TEAM_ENTRY_SCREENS = ('explore', 'battle', 'story_skip', 'skip', 'tutorial', 'tap_close')
SETTLE = {'mvp': 0.8}
SETTLE_DEFAULT = 0.3
# Steam 19/12: explore -> None -> explore chớp ở nhịp vòng lặp: p99 (max) 0.47 s, n=15 -> 0.47 x 1.5 ~ 0.75 (trước 1.5).
# Mẫu là khung explore, chưa phải chuyển cảnh sau act(): lần chạy thật kế tiếp xem không có cú bấm lại sau khi màn mờ dần.
GONE_HOLD = 0.75
FADE_WAIT = 1.5       # màn thua / popup còn mờ dần sau cú Confirm: thua 1,4 s, popup < 0,6 s (chạy thật 19/12)
CLEAR_FIRST = 2.1     # Steam 19/12, n=12: chạm ở +0,63 s luôn hụt (12/12), ở +2,32-2,46 s luôn ăn (12/12)
CLEAR_DELAY = 1.5
CLEAR_TAPS = 8
POPUP_TAPS = 8
LOOP_SLEEP = 0.1
BATTLE_SLEEP = 0.8         # đang đánh: xem màn hình mỗi 0.8 s (đồng bộ Android) để nhẹ máy
UNKNOWN_LIMIT = 60.0       # không nhận ra màn nào quá ngần ấy giây (ngoài lúc đánh) -> dừng
STATIC_LIMIT = 30.0        # màn hình đứng yên mà không có việc gì để làm quá ngần ấy giây -> dừng
STILL_DIFF = 2.0
# Nút hướng phải giữ nguyên ngần ấy giây mới chọn: vào phòng có rương, lúc đầu chỉ hiện 1 nút (đường vừa tới)
JUNCTION_STABLE = 0.6
JUNCTION_STABLE_SINGLE = 1.8   # chỉ 1 nút (ngõ cụt / phòng rương đang mở): chờ lâu hơn mới quyết định
JUNCTION_WAIT = 4.0
DIRECTION_TAPS = 2         # bấm một hướng ngần ấy lần mà nhóm không đi: dừng
MOVE_HOLD = 0.4            # la bàn biến mất liên tục ngần ấy giây = nhóm đã đi theo hướng vừa bấm
EXPLORE_STUCK = 45.0       # trong mê cung không có nút hướng nào quá ngần ấy giây (Auto đi) -> dừng
TENT_TRIES = 4             # số chỗ dừng khác nhau thử bấm nút trại khi bấm mà không mở được
TENT_WAIT = 3.0            # bấm lều mà không hiện popup Camping trong ngần ấy giây = chưa cắm trại được
CLICK_MOVE_DELAY = 0.04
CLICK_HOLD = 0.12
MIN_CONTENT_W = 720
POINTER_STILL = 1.0
POINTER_TIMEOUT = 10.0
MIN_SHARP_W = 960
TAP_DELAY = (0.10, 0.20)
TAP_JITTER = 0.15
TAP_HOLD = (0.10, 0.20)
TAP_OFFSET = (40, 10)
HISTORY = os.path.join(LOGS, 'history.csv')
RECENT_FRAMES, RECENT_EVERY = 30, 0.5
DIAG = os.path.join(LOGS, 'diag')
DIAG_KEEP_RUNS = 5
HISTORY_FIELDS = ['started', 'minutes', 'battles', 'morale', 'outcome', 'result']

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass


def imread(path, flags=cv2.IMREAD_COLOR):
    """cv2.imread không mở được đường dẫn có ký tự tiếng Việt -> đọc bằng numpy."""
    try:
        return cv2.imdecode(np.fromfile(path, dtype=np.uint8), flags)
    except (OSError, ValueError):
        return None


def imwrite(path, img):
    ok, buf = cv2.imencode('.png', img)
    if ok:
        buf.tofile(path)
    return ok


def keep_awake(on):
    try:        # ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x1 | 0x2 if on else 0))
    except Exception:
        pass


def region(img, spec):
    """Vùng (x0, y0, x1, y1) của hằng (vùng, neo) trên ảnh khung chuẩn `img` (dời theo nhóm neo, giữ trong ảnh)."""
    reg, anchor = spec
    return shift_reg(reg, layout(img)[ANCHORS[anchor]], img.shape[1])


def point(img, spec):
    """Điểm (x, y) của hằng (điểm, neo) trên ảnh khung chuẩn `img`."""
    pt, anchor = spec
    return shift_pt(pt, layout(img)[ANCHORS[anchor]])


def inside(pt, box):
    x, y = pt
    x0, y0, x1, y1 = box
    return x0 <= x <= x1 and y0 <= y <= y1


class BotError(Exception):
    """Lỗi khiến bot phải dừng (màn hình lạ, thao tác không có tác dụng...)."""


class LabyrinthMismatch(BotError):
    """Đọc ra tên một mê cung khác (không phải chữ bị che): dừng ngay, không đọc lại."""


class StopRequested(Exception):
    """Người dùng bấm Dừng (không phải lỗi)."""


class Finished(Exception):
    """Lượt chạy kết thúc ở màn chọn Area: outcome 'done' (xong tuyến), 'stopped' (thua rồi ra) hoặc 'failed'."""

    def __init__(self, text, outcome='done'):
        super().__init__(text)
        self.outcome = outcome


# ================================================================== Cửa sổ game (chép từ Auto Repeat Battle)
def _process_image(pid):
    """Read the executable of the window owner; deny unknown/unreadable processes."""
    process = win32api.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    try:
        buf = ctypes.create_unicode_buffer(32768)
        size = ctypes.c_uint32(len(buf))
        if ctypes.windll.kernel32.QueryFullProcessImageNameW(
                ctypes.c_void_p(int(process)), 0, buf, ctypes.byref(size)):
            return buf.value
        return None
    finally:
        process.Close()


def _is_steam_image(path):
    parts = PureWindowsPath(path).parts if path else ()
    return tuple(part.casefold() for part in parts[-4:]) == (
        'steamapps', 'common', 'epic seven', 'epicseven_steam.exe')


class GameWindow:
    TITLES = ('Epic Seven', '에픽세븐')

    def __init__(self):
        self.hwnd, self._pid = 0, 0
        self._held = None

    def find(self) -> bool:
        found = []

        def cb(h, _):
            try:
                if (win32gui.IsWindowVisible(h) and win32gui.GetWindowText(h) in self.TITLES
                        and win32gui.GetClassName(h) == 'GLFW30'):
                    _, pid = win32process.GetWindowThreadProcessId(h)
                    if pid and _is_steam_image(_process_image(pid)):
                        found.append((h, pid))
            except (OSError, pywintypes.error):
                pass  # Window was closed or process identity could not be verified.

        win32gui.EnumWindows(cb, None)
        self.hwnd, self._pid = max(found, default=(0, 0))
        self._held = None
        return bool(self.hwnd)

    def alive(self) -> bool:
        try:
            return (bool(self.hwnd) and bool(self._pid) and win32gui.IsWindow(self.hwnd)
                    and win32process.GetWindowThreadProcessId(self.hwnd)[1] == self._pid)
        except (OSError, pywintypes.error):
            return False

    def minimized(self) -> bool:
        return bool(win32gui.IsIconic(self.hwnd))

    def restore_no_focus(self):
        win32gui.ShowWindow(self.hwnd, win32con.SW_SHOWNOACTIVATE)

    def set_topmost(self, on):
        after = win32con.HWND_TOPMOST if on else win32con.HWND_NOTOPMOST
        flags = win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE
        try:
            win32gui.SetWindowPos(self.hwnd, after, 0, 0, 0, 0, flags)
        except Exception:
            return False
        return self.is_topmost() == bool(on)

    def is_topmost(self):
        return bool(win32gui.GetWindowLong(self.hwnd, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOPMOST)

    def client_size(self):
        _, _, cw, ch = win32gui.GetClientRect(self.hwnd)
        return cw, ch

    def set_client_size(self, w, h, shrink=False):
        """Đổi vùng hiển thị (client) của cửa sổ game thành w x h; trả về None nếu được, hoặc khoá chữ lỗi (i18n)."""
        if self.minimized() or win32gui.GetWindowLong(self.hwnd, win32con.GWL_STYLE) & win32con.WS_MAXIMIZE:
            self.restore_no_focus()
        if not win32gui.GetWindowLong(self.hwnd, win32con.GWL_STYLE) & win32con.WS_CAPTION:
            return 'size_fail_fullscreen'
        left, top, right, bottom = win32gui.GetWindowRect(self.hwnd)
        _, _, cw, ch = win32gui.GetClientRect(self.hwnd)
        fw, fh = right - left - cw, bottom - top - ch
        monitor = win32api.MonitorFromWindow(self.hwnd, win32con.MONITOR_DEFAULTTONEAREST)
        ml, mt, mr, mb = win32api.GetMonitorInfo(monitor)['Work']
        if shrink and (w + fw > mr - ml or h + fh > mb - mt):
            fit = min(w, mr - ml - fw, (mb - mt - fh) * 16 // 9)
            fit -= fit % 16
            if fit >= MIN_SHARP_W:
                w, h = fit, fit * 9 // 16
        ww, wh = w + fw, h + fh
        if ww > mr - ml or wh > mb - mt:
            return 'size_fail_too_big'
        x, y = min(max(left, ml), mr - ww), min(max(top, mt), mb - wh)
        win32gui.SetWindowPos(self.hwnd, 0, x, y, ww, wh, win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)
        _, _, cw, ch = win32gui.GetClientRect(self.hwnd)
        return None if (cw, ch) == (w, h) else 'size_fail_other'

    def cursor_on_game(self):
        try:
            pos = win32gui.GetCursorPos()
            under = win32gui.WindowFromPoint(pos)
        except pywintypes.error:
            return None
        return pos if under and ctypes.windll.user32.GetAncestor(under, 2) == self.hwnd else None   # GA_ROOT

    def _post(self, msg, wparam, lparam):
        if not self.alive():
            raise BotError(t('err_no_window'))
        try:
            win32gui.PostMessage(self.hwnd, msg, wparam, lparam)
        except pywintypes.error as e:
            if e.winerror == 5:
                raise BotError(t('err_need_admin')) from None
            raise

    def _content_rect(self):
        _, _, cw, ch = win32gui.GetClientRect(self.hwnd)
        if cw <= 0 or ch <= 0:
            return None
        ratio = BASE_W / BASE_H
        if cw / ch > ratio + 0.01:
            w = int(round(ch * ratio))
            return (cw - w) // 2, 0, w, ch, cw, ch
        if cw / ch < ratio - 0.01:
            h = int(round(cw / ratio))
            return 0, (ch - h) // 2, cw, h, cw, ch
        return 0, 0, cw, ch, cw, ch

    def capture(self):
        """Ảnh BGR đã chuẩn hóa về khung chuẩn BASE_W x BASE_H (Steam luôn 16:9), hoặc None nếu không chụp được."""
        if not self.alive() or self.minimized():
            return None
        rect = self._content_rect()
        if rect is None:
            return None
        ox, oy, w, h, cw, ch = rect
        hwnd_dc = win32gui.GetWindowDC(self.hwnd)
        mfc_dc = win32ui.CreateDCFromHandle(hwnd_dc)
        mem_dc = mfc_dc.CreateCompatibleDC()
        bmp = win32ui.CreateBitmap()
        try:
            bmp.CreateCompatibleBitmap(mfc_dc, cw, ch)
            mem_dc.SelectObject(bmp)
            if not ctypes.windll.user32.PrintWindow(self.hwnd, mem_dc.GetSafeHdc(), 3):   # CLIENTONLY|RENDERFULL
                return None
            raw = np.frombuffer(bmp.GetBitmapBits(True), dtype=np.uint8).reshape(ch, cw, 4)
            img = raw[oy:oy + h, ox:ox + w, :3]
        finally:
            try:
                win32gui.DeleteObject(bmp.GetHandle())
            except Exception:
                pass
            mem_dc.DeleteDC()
            mfc_dc.DeleteDC()
            win32gui.ReleaseDC(self.hwnd, hwnd_dc)
        if img.size == 0 or img.max() < 10:
            return None
        interp = cv2.INTER_AREA if w > BASE_W else cv2.INTER_LINEAR
        return cv2.resize(img, (BASE_W, BASE_H), interpolation=interp)

    def content_width(self):
        rect = self._content_rect()
        return rect[2] if rect else 0

    def to_base(self, sx, sy):
        rect = self._content_rect()
        if rect is None:
            return None
        ox, oy, w, h, _, _ = rect
        cx, cy = win32gui.ScreenToClient(self.hwnd, (sx, sy))
        bx, by = (cx - ox) * BASE_W / w, (cy - oy) * BASE_H / h
        return (round(bx), round(by)) if 0 <= bx < BASE_W and 0 <= by < BASE_H else None

    def release(self):
        held = getattr(self, '_held', None)
        if held is not None:
            self._post(win32con.WM_LBUTTONUP, 0, held)
            self._held = None

    def click(self, bx, by, hold=CLICK_HOLD):
        rect = self._content_rect()
        if rect is None:
            raise BotError(t('err_no_rect'))
        ox, oy, w, h, _, _ = rect
        lp = win32api.MAKELONG(int(ox + bx * w / BASE_W), int(oy + by * h / BASE_H))
        self._post(win32con.WM_MOUSEMOVE, 0, lp)
        time.sleep(CLICK_MOVE_DELAY)
        self._post(win32con.WM_MOUSEMOVE, 0, lp)
        self._held = lp
        self._post(win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, lp)
        try:
            time.sleep(hold)
            self._post(win32con.WM_MOUSEMOVE, win32con.MK_LBUTTON, lp)
        finally:
            self.release()


class EmuWindow(BaseEmuWindow):
    """Giả lập Android qua ADB (BlueStacks...): chụp ảnh về khung chuẩn, bấm một lần (shared/base_layout.BaseEmuWindow).
    Tuyến Tirel chỉ cần bấm; giữ / kéo / bấm đúp không có trên đường ADB nên báo lỗi ngay (dừng an toàn)."""

    def release(self):
        """Không có cú giữ nào để thả (ADB chỉ bấm)."""

    def press(self, *_args, **_kw):
        raise BotError(t('err_emu_unsupported'))

    def drag(self, *_args, **_kw):
        raise BotError(t('err_emu_unsupported'))

    def double_click(self, *_args, **_kw):
        raise BotError(t('err_emu_unsupported'))


# ================================================================== Đọc số morale
class MoraleReader:
    """Đọc số trắng trong ô morale: tách từng chữ số (vùng trắng liền), so với mẫu chữ số (assets/digits.png, mỗi chữ số
    một ô GW x GH); dấu trừ là gạch ngang ngắn ngay trước chữ số đầu."""
    GW, GH = 8, 14

    def __init__(self, sheet=None):
        if sheet is None:
            sheet = imread(os.path.join(ASSETS, 'digits.png'), cv2.IMREAD_GRAYSCALE)
        if sheet is None:
            raise FileNotFoundError(t('err_assets_missing', name='digits'))
        self.t = {str(d): sheet[:, d * self.GW:(d + 1) * self.GW].astype(np.float32) / 255 for d in range(10)}

    @classmethod
    def glyphs(cls, crop):
        """[(x, '-' hoặc 'd', ảnh chữ số GW x GH)] từ trái sang phải."""
        c = crop.astype(np.int16)
        mask = ((c.min(axis=2) > 160) & (c.max(axis=2) - c.min(axis=2) < 70)).astype(np.uint8)
        mask[:, :MORALE_DIGIT_X0] = 0
        n, lab, st, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
        digits = []
        for i in range(1, n):
            x, y, w, h, area = st[i]
            if area >= 3 and 9 <= h <= 16 and w <= 14 and y >= 4:
                g = cv2.resize((lab[y:y + h, x:x + w] == i).astype(np.float32), (cls.GW, cls.GH),
                               interpolation=cv2.INTER_AREA)
                digits.append((x, 'd', g))
        digits.sort(key=lambda o: o[0])
        if digits:
            for i in range(1, n):
                x, y, w, h, area = st[i]
                if (h <= 3 and 3 <= w <= 9 and 15 <= y + h / 2 <= 22 and x + w <= digits[0][0]
                        and digits[0][0] - (x + w) <= 6):
                    return [(x, '-', None)] + digits
        return digits

    def read(self, img):
        """Morale đang hiện (int) hoặc None nếu không đọc được."""
        x0, y0, x1, y1 = region(img, MORALE_REGION)
        gs = self.glyphs(img[y0:y1, x0:x1])
        if not gs or not 1 <= sum(k == 'd' for _, k, _ in gs) <= 2:
            return None
        text = ''.join('-' if k == '-' else min(self.t, key=lambda ch: float(((self.t[ch] - g) ** 2).sum()))
                       for _, k, g in gs)
        try:
            value = int(text)
        except ValueError:
            return None
        return value if abs(value) <= 50 else None       # đang đổi số, hai số chồng nhau (03/12: -7 / -8 thành -78)


# ================================================================== Nhận diện màn hình
# Windows' local en-US OCR recognizer. Feed only the small title crop, never
# a full frame, a filename, or user-controlled PowerShell code. No temp files.
_LABYRINTH_OCR_SCRIPT = r"""
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Globalization.Language,Windows.Globalization,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.SoftwareBitmap,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
$method=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Length -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
function Wait-Ocr($operation, [Type]$type) {
    $task=$method.MakeGenericMethod($type).Invoke($null,@($operation))
    $task.Wait()
    return $task.Result
}
$culture=[Windows.Globalization.Language]::new('en-US')
$engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($culture)
if ($null -eq $engine) { exit 1 }
$bytes=[Convert]::FromBase64String([Console]::In.ReadToEnd())
$memory=[System.IO.MemoryStream]::new($bytes)
$stream=[System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($memory)
try {
    $decoder=Wait-Ocr ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap=Wait-Ocr ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    try {
        $result=Wait-Ocr ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
        [Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
        [Console]::Out.Write($result.Text)
    } finally {
        $bitmap.Dispose()
    }
} finally {
    $stream.Dispose()
    $memory.Dispose()
}
"""
_LABYRINTH_OCR_COMMAND = base64.b64encode(_LABYRINTH_OCR_SCRIPT.encode('utf-16-le')).decode('ascii')
_LABYRINTH_OCR_TIMEOUT = 5


def _read_labyrinth_title(crop):
    if os.name != 'nt':
        return None
    try:
        scaled = cv2.resize(crop, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
        scaled = cv2.copyMakeBorder(scaled, 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=(0, 0, 0))
        ok, png = cv2.imencode('.png', scaled)
        if not ok:
            return None
        exe = os.path.join(win32api.GetSystemDirectory(), 'WindowsPowerShell', 'v1.0', 'powershell.exe')
        result = subprocess.run(
            [exe, '-NoLogo', '-NoProfile', '-NonInteractive', '-EncodedCommand', _LABYRINTH_OCR_COMMAND],
            input=base64.b64encode(png), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=_LABYRINTH_OCR_TIMEOUT, creationflags=subprocess.CREATE_NO_WINDOW, check=True,
        )
        if len(result.stdout) <= 256:
            return result.stdout.decode('utf-8')
    except (OSError, UnicodeDecodeError, subprocess.SubprocessError, pywintypes.error, cv2.error):
        pass
    return None


def _crop(img, spec):
    if img is None or img.ndim != 3 or img.shape[0] != BASE_H or img.dtype != np.uint8:
        return None
    x0, y0, x1, y1 = region(img, spec)
    return img[y0:y1, x0:x1]


def _crop_key(crop):
    """Khoá so sánh của một vùng chữ: ảnh xám nhỏ (so bằng độ lệch trung bình, chịu được nhiễu vài điểm của ADB)."""
    return None if crop is None else cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY).astype(np.int16)


def same_key(a, b):
    return (a is not None and b is not None and a.shape == b.shape
            and float(np.abs(a - b).mean()) < TITLE_KEY_DIFF)


def _title_text_key(text):
    # Normalize case, horizontal whitespace and typographic apostrophes only.
    # Do not accept substring matches, other modes containing "Azmakalis", or multi-line results.
    if not isinstance(text, str) or not text.isprintable():
        return None
    return ' '.join(text.replace('’', "'").casefold().split())


_LABYRINTH_TITLES = {_title_text_key(title): key for key, title in LABYRINTH_CHOICES.items()}

class Vision:
    # Ảnh mẫu (assets/<tên>.png, đúng các mẫu build_assets.py cắt từ ảnh gốc 960x540)
    NAMES = ('area_select_team', 'team_start', 'team_title', 'auto_assign_title', 'skip_tutorial',
             'cmp_n', 'cmp_e', 'cmp_w', 'cmp_s', 'hud_potion', 'topbar', 'npc_bubble', 'lbl_portal',
             'pop_camping', 'pop_cancel', 'pop_portal', 'pop_waypoint', 'pop_confirm', 'map_close', 'map_pin',
             'map_area2_label', 'camp_back', 'camp_left', 'camp_bubble', 'camp_topic_title', 'dialog_mark',
             'tap_close', 'clear_text', 'mvp_results', 'defeat_failed', 'retry_btn', 'retry_free', 'leave_btn',
             'retry_title', 'retry_pop_free', 'retry_pop_cancel', 'battle_glass', 'battle_auto_off',
             'skip_btn', 'skip_text', 'skip_buttons')

    def __init__(self, templates=None, digits=None):
        """`templates`: {tên: ảnh BGR} thay cho assets/ (test); thiếu ảnh mẫu nào thì báo lỗi."""
        self.t = {}
        for name in self.NAMES:
            img = templates.get(name) if templates is not None else imread(os.path.join(ASSETS, f'{name}.png'))
            if img is None:
                raise FileNotFoundError(t('err_assets_missing', name=name))
            self.t[name] = img
        self.morale_reader = MoraleReader(digits)
        self._title_cache = None
        self._area_cache = None

    # --- so khớp ảnh mẫu
    @staticmethod
    def best(img, tmpl, reg):
        x0, y0, x1, y1 = reg
        th, tw = tmpl.shape[:2]
        if x1 - x0 < tw or y1 - y0 < th:
            return -1.0, (x0, y0)
        res = cv2.matchTemplate(img[y0:y1, x0:x1], tmpl, cv2.TM_CCOEFF_NORMED)
        _, mx, _, loc = cv2.minMaxLoc(res)
        return float(mx), (loc[0] + x0, loc[1] + y0)

    def _mark(self, img, name, spec):
        """(độ khớp, độ sáng so với ảnh mẫu, tâm chỗ khớp)."""
        tmpl = self.t[name]
        score, (x, y) = self.best(img, tmpl, region(img, spec))
        th, tw = tmpl.shape[:2]
        return score, img[y:y + th, x:x + tw].mean() / max(1.0, tmpl.mean()), (x + tw // 2, y + th // 2)

    def _bright_match(self, img, name, spec):
        score, bright, _ = self._mark(img, name, spec)
        return score >= SCREEN_THRESHOLD and bright > COVERED_BRIGHT

    def _match(self, img, name, spec):
        return self._mark(img, name, spec)[0] >= SCREEN_THRESHOLD

    @staticmethod
    def is_connection_error(img):
        """Dải xanh "There was a connection error. Please try to connect again." của game (shared/steam_window.py)."""
        return connection_error(img, img.shape[1])

    def popup(self, img):
        """Loại popup 2 nút đang mở: 'camping' / 'waypoint' / 'portal' / 'other' (có nút Cancel, tiêu đề lạ), hoặc None."""
        if not self._match(img, 'pop_cancel', POPUP_CANCEL_REGION):
            return None
        for name, kind in POPUPS.items():
            if self._match(img, name, POPUP_TITLE_REGION):
                return kind
        return 'other'

    # --- tên mê cung / Area (OCR, chỉ trên vùng chữ nhỏ)
    def labyrinth_title_key(self, img, screen):
        spec = LABYRINTH_TITLE_REGIONS.get(screen)
        return None if spec is None else _crop_key(_crop(img, spec))

    def area_key(self, img, screen):
        spec = AREA_NAME_REGIONS.get(screen)
        return None if spec is None else _crop_key(_crop(img, spec))

    def labyrinth_id(self, img, screen):
        spec = LABYRINTH_TITLE_REGIONS.get(screen)
        crop = None if spec is None else _crop(img, spec)
        if crop is None:
            return None
        key = _crop_key(crop)
        if self._title_cache is None or self._title_cache[0] != screen or not same_key(self._title_cache[1], key):
            self._title_cache = screen, key, _LABYRINTH_TITLES.get(_title_text_key(_read_labyrinth_title(crop)))
        return self._title_cache[2]

    def area_ok(self, img, screen):
        """Tên Area trên màn chọn Area / xếp đội đúng là Hall of Silence (Area 1 của Tirel)."""
        spec = AREA_NAME_REGIONS.get(screen)
        crop = None if spec is None else _crop(img, spec)
        if crop is None:
            return False
        key = _crop_key(crop)
        if self._area_cache is None or self._area_cache[0] != screen or not same_key(self._area_cache[1], key):
            self._area_cache = screen, key, _title_text_key(_read_labyrinth_title(crop)) == _title_text_key(AREA_NAME)
        return self._area_cache[2]

    def npc_name(self, img):
        """Tên NPC trong khung lời thoại (OCR), hoặc None. Chỉ để ghi nhật ký."""
        crop = _crop(img, NPC_NAME_REGION)
        return None if crop is None else _title_text_key(_read_labyrinth_title(crop))

    # --- màn hình
    def screen(self, img):
        """Tên màn hình đang hiện:
        'connection', 'story_skip', 'skip', 'retry_popup', 'auto_assign', 'popup' (xem popup()), 'tutorial', 'tap_close',
        'map', 'camp_topic', 'camp_scene', 'camp_dialog', 'explore' (trong mê cung, không bị che), 'defeat', 'battle',
        'mvp', 'team', 'area_select', 'clear', hoặc None (chuyển cảnh / màn lạ)."""
        if self.is_connection_error(img):
            return 'connection'
        if self._match(img, 'skip_text', SKIP_TEXT_REGION) and self._match(img, 'skip_buttons', SKIP_BUTTONS_REGION):
            return 'story_skip'
        if self.skip_point(img):
            return 'skip'
        if self._match(img, 'retry_title', RETRY_TITLE_REGION) and \
                self._match(img, 'retry_pop_cancel', RETRY_POP_CANCEL_REGION):
            return 'retry_popup'
        if self._match(img, 'auto_assign_title', AUTO_ASSIGN_REGION):
            return 'auto_assign'
        if self.popup(img):
            return 'popup'
        if self.skip_tutorial_point(img):
            return 'tutorial'
        if self.tap_close_point(img):
            return 'tap_close'
        if self._bright_match(img, 'map_close', MAP_CLOSE_REGION):
            return 'map'
        if self._match(img, 'camp_topic_title', CAMP_TOPIC_REGION):
            return 'camp_topic'
        if self._bright_match(img, 'camp_back', CAMP_BACK_REGION) and self._match(img, 'camp_left', CAMP_LEFT_REGION):
            return 'camp_scene'
        if self._match(img, 'dialog_mark', DIALOG_MARK_REGION) and not self._match(img, 'hud_potion',
                                                                                  HUD_POTION_REGION):
            return 'camp_dialog'
        if self._bright_match(img, 'hud_potion', HUD_POTION_REGION):
            return 'explore'
        if self._match(img, 'defeat_failed', FAILED_REGION) and (self._bright_match(img, 'retry_btn', RETRY_REGION)
                                                                 or self._bright_match(img, 'leave_btn', LEAVE_REGION)):
            return 'defeat'
        if self._match(img, 'battle_glass', BATTLE_GLASS_REGION):
            return 'battle'
        if self._bright_match(img, 'mvp_results', MVP_RESULTS_REGION):
            return 'mvp'
        if self._bright_match(img, 'team_start', TEAM_START_REGION) and self._match(img, 'team_title',
                                                                                     TEAM_TITLE_REGION):
            return 'team'
        if self._bright_match(img, 'area_select_team', SELECT_TEAM_REGION):
            return 'area_select'
        if self._match(img, 'clear_text', CLEAR_REGION):
            return 'clear'
        return None

    # --- trong mê cung
    def compass(self, img):
        """Các nút hướng đang hiện ở ngã rẽ: {'N': (x, y), ...} (chỉ nút sáng, không bị popup che)."""
        out = {}
        reach = COMPASS_HALF + COMPASS_PAD
        for d, (cx, cy) in COMPASS.items():
            spec = ((cx - reach, cy - reach, cx + reach, cy + reach), 'C')
            score, bright, center = self._mark(img, 'cmp_' + d.lower(), spec)
            if score >= COMPASS_THRESHOLD and bright > COVERED_BRIGHT:
                out[d] = center
        return out

    def portal_label(self, img):
        """Tâm nhãn "Clear Portal" trên cổng, hoặc None."""
        score, bright, center = self._mark(img, 'lbl_portal', LBL_PORTAL_REGION)
        return center if score >= SCREEN_THRESHOLD and bright > COVERED_BRIGHT else None

    def npc_bubble(self, img):
        """Tâm bong bóng "..." trên đầu NPC còn nói chuyện được, hoặc None."""
        score, bright, center = self._mark(img, 'npc_bubble', NPC_BUBBLE_REGION)
        return center if score >= NPC_BUBBLE_MATCH and bright > COVERED_BRIGHT else None

    def morale(self, img):
        return self.morale_reader.read(img)

    def topbar_ok(self, img):
        """Thanh nút góc trên phải (? và x2) đang hiện rõ, đúng chỗ."""
        white = lambda im: (im.min(axis=2) > TOPBAR_WHITE).astype(np.float32)
        x0, y0, x1, y1 = region(img, TOPBAR_REGION)
        res = cv2.matchTemplate(white(img[y0:y1, x0:x1]), white(self.t['topbar']), cv2.TM_CCOEFF_NORMED)
        _, score, _, (x, y) = cv2.minMaxLoc(res)
        ax, ay = point(img, TOPBAR_AT)
        return score >= TOPBAR_MATCH and abs(x + x0 - ax) <= 3 and abs(y + y0 - ay) <= 3

    @staticmethod
    def auto_icon(img):
        """Nét trắng của biểu tượng Auto (so hai khung cách 0.3 s: đổi = đang quay = Auto bật)."""
        x0, y0, x1, y1 = region(img, AUTO_ICON)
        return (img[y0:y1, x0:x1].min(axis=2) > TOPBAR_WHITE).astype(np.float32)

    def battle_auto_off_point(self, img):
        """Trong trận: tâm nút Auto nếu đang tắt (chưa bấm bật), ngược lại None."""
        score, bright, center = self._mark(img, 'battle_auto_off', BATTLE_AUTO_REGION)
        return center if score >= BATTLE_AUTO_THRESHOLD and bright > COVERED_BRIGHT else None

    # --- bản đồ lớn và popup Waypoint
    def area2_label_pin(self, img):
        """Điểm cột mốc cửa ra Area 2 tính từ nhãn "...Training Ground" trên bản đồ lớn, hoặc None (không thấy nhãn)."""
        score, _, (x, y) = self._mark(img, 'map_area2_label', MAP_LABEL_REGION)
        return (x + AREA2_PIN_DX, y + AREA2_PIN_DY) if score >= MAP_LABEL_MATCH else None

    def pin_reached(self, img, at, match=PIN_MATCH):
        """Tâm cột mốc trắng (đã tới) trong PIN_SEARCH điểm ảnh quanh `at`, hoặc None (xám / không có cột mốc)."""
        tmpl = self.t['map_pin']
        th, tw = tmpl.shape[:2]
        x0, y0 = at[0] - tw // 2 - PIN_SEARCH, at[1] - th // 2 - PIN_SEARCH
        reg = (max(0, x0), max(0, y0), min(img.shape[1], x0 + tw + 2 * PIN_SEARCH),
               min(img.shape[0], y0 + th + 2 * PIN_SEARCH))
        score, (x, y) = self.best(img, tmpl, reg)
        if score < match or img[y:y + th, x:x + tw].mean() / max(1.0, tmpl.mean()) < PIN_BRIGHT:
            return None
        return x + tw // 2, y + th // 2

    def pin_covered(self, img, at):
        """`at` nằm dưới nút hướng: chỗ nút N vẽ trên bản đồ (MAP_N_BUTTON), hoặc thấy một nút hướng có tâm cách `at`
        không quá PIN_COVER."""
        nx, ny = point(img, MAP_N_BUTTON)
        if abs(at[0] - nx) <= PIN_COVER and abs(at[1] - ny) <= PIN_COVER:
            return True
        reach = PIN_COVER + COMPASS_HALF
        h, w = img.shape[:2]
        reg = (max(0, at[0] - reach), max(0, at[1] - reach), min(w, at[0] + reach), min(h, at[1] + reach))
        for d in COMPASS:
            tmpl = self.t['cmp_' + d.lower()]
            score, (x, y) = self.best(img, tmpl, reg)
            th, tw = tmpl.shape[:2]
            if score >= COMPASS_THRESHOLD and img[y:y + th, x:x + tw].mean() / max(1.0, tmpl.mean()) > COVERED_BRIGHT:
                return True
        return False

    def start_pin(self, img):
        """Tâm cột mốc cổng ban đầu để bấm, chỉ khi thấy nhãn Area 2, cột mốc trắng đúng chỗ và không bị nút hướng đè;
        không thì None (không bấm)."""
        a2 = self.area2_label_pin(img)
        pin = None if a2 is None else self.pin_reached(img, (a2[0] + START_PIN_DX, a2[1] + START_PIN_DY),
                                                        START_PIN_MATCH)
        return None if pin is None or self.pin_covered(img, pin) else pin

    def waypoint_confirm(self, img):
        """Popup Waypoint: nút phải ghi "Confirm"."""
        return self._match(img, 'pop_confirm', POP_CONFIRM_REGION)

    # --- cắm trại
    def camp_bubbles(self, img):
        """Bong bóng "..." trên đầu các nhân vật còn nói chuyện được: [(x, y)] từ trái sang phải."""
        tmpl = self.t['camp_bubble']
        th, tw = tmpl.shape[:2]
        x0, y0, x1, y1 = region(img, CAMP_BUBBLE_REGION)
        res = cv2.matchTemplate(img[y0:y1, x0:x1], tmpl, cv2.TM_CCOEFF_NORMED)
        out = []
        for _ in range(6):
            _, mx, _, (x, y) = cv2.minMaxLoc(res)
            if mx < SCREEN_THRESHOLD:
                break
            out.append((x0 + x + tw // 2, y0 + y + th // 2))
            res[max(0, y - th):y + th, max(0, x - tw):x + tw] = -1
        return sorted(out)

    @staticmethod
    def up_arrows(img, topic):
        """Số mũi tên cam đi lên (morale tăng) trong hàng "Morale Change" của chủ đề `topic` (tâm nút trên khung chuẩn,
        đã dời theo neo)."""
        dx = layout(img)[ANCHORS['R']]
        y = topic[1] + TOPIC_ARROW_DY
        count = 0
        for x in TOPIC_ARROW_X:
            x += dx
            win = img[y - 8:y + 8, x - 10:x + 10].astype(np.int16)
            b, g, r = win[..., 0], win[..., 1], win[..., 2]
            mask = (r > 180) & (g > 70) & (g < 190) & (b < 90)
            if mask.sum() < TOPIC_ARROW_MIN:
                continue
            rows = np.nonzero(mask.any(axis=1))[0]
            top, bottom = mask[rows[0]].sum(), mask[rows[-1]].sum()
            if bottom > top:                       # tam giác đỉnh hướng lên: hàng dưới rộng hơn hàng trên
                count += 1
        return count

    def camp_topic(self, img):
        """Tâm chủ đề đầu tiên tăng morale cả 3 nhân vật (đã dời theo neo), hoặc None."""
        topics = [point(img, (p, 'R')) for p in CAMP_TOPICS]
        return next((p for p in topics if self.up_arrows(img, p) == 3), None)

    # --- nút chung
    def skip_point(self, img):
        score, bright, center = self._mark(img, 'skip_btn', SKIP_CORNER_REGION)
        return center if score >= SCREEN_THRESHOLD and bright > COVERED_BRIGHT else None

    def skip_tutorial_point(self, img):
        score, bright, center = self._mark(img, 'skip_tutorial', SKIP_TUTORIAL_REGION)
        return center if score >= SCREEN_THRESHOLD and bright > COVERED_BRIGHT else None

    def tap_close_point(self, img):
        tmpl = self.t['tap_close']
        score, (x, y) = self.best(img, tmpl, region(img, TAP_CLOSE_REGION))
        if score < SCREEN_THRESHOLD:
            return None
        th, tw = tmpl.shape[:2]
        return x + tw // 2, y + th // 3

    # --- CLEAR / thua
    def retry_free(self, img):
        """Màn thua: nút Retry có ô "Free" (không tốn Skystone)."""
        return self._match(img, 'retry_free', RETRY_FREE_REGION)

    def retry_pop_free(self, img):
        """Popup Retry: nút Confirm ghi "Free"."""
        return self._match(img, 'retry_pop_free', RETRY_POP_FREE_REGION)

    def leave_ok(self, img):
        """Màn thua có chữ FAILED và nút Leave sáng, đúng chỗ."""
        return self._match(img, 'defeat_failed', FAILED_REGION) and self._bright_match(img, 'leave_btn', LEAVE_REGION)


# ================================================================== Cài đặt
@dataclass
class Settings:
    camp: bool = True                    # tự cắm trại (một lần mỗi lượt)
    camp_morale: int = -10               # ... khi morale <= ngần ấy
    battle_timeout_min: float = 10.0     # một trận lâu hơn ngần ấy phút thì dừng
    stop_hotkey: str = 'f10'
    theme: str = 'light'
    pin_game: bool = False
    tap_delay: bool = False
    tap_offset: bool = False
    sound: bool = True
    tracker: bool = True
    app_pos: list = None
    tracker_pos: list = None
    language: str = 'en'
    labyrinth_id: str = RELEASE_LABYRINTH
    follow_guide: bool = True
    auto_restore: bool = False           # giả lập bị thu nhỏ: tự mở lại (tắt: chờ người dùng mở lại)
    source: str = ''                     # 'steam' / 'emulator' (trống: tự dò lần đầu)
    adb_serial: str = ''                 # địa chỉ ADB tự nhập cho giả lập (trống: tự dò)
    emulator_choice: list = None         # [tên giả lập, serial] người dùng chọn trong ô Chọn giả lập

    def __post_init__(self):
        # Bản phát hành đầu chỉ chạy Tirel Castle in Chaos, Area 1 theo tuyến (SPEC §0): cài đặt cũ không đổi được.
        self.labyrinth_id = RELEASE_LABYRINTH
        self.follow_guide = True

    @classmethod
    def load(cls):
        try:
            with open(SETTINGS, encoding='utf-8') as f:
                data = json.load(f)
        except (OSError, ValueError):
            return cls()
        if not isinstance(data, dict):
            return cls()
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})

    def save(self):
        os.makedirs(DATA, exist_ok=True)
        with open(SETTINGS, 'w', encoding='utf-8') as f:
            json.dump(asdict(self), f, indent=2)


# ================================================================== Bot
class LabyrinthBot:
    def __init__(self, window, settings: Settings, on_log=None, on_update=None, vision=None, on_activity=None):
        self.win = window
        self.cfg = settings
        self.vision = vision or Vision()
        self.on_log = on_log or (lambda msg, level: print(msg))
        self.on_update = on_update or (lambda bot: None)
        self._on_activity = on_activity
        self._activity_next = 0.0         # lần sớm nhất được báo lại mốc thống kê sử dụng (time.time())
        self._stop = threading.Event()
        self.thread = None
        self.battles = 0
        self.losses = 0
        self.morale = None          # morale đọc được gần nhất
        self.steps = 0              # số lần chọn hướng
        self.camped = False
        self.exiting = False        # đã Retry (miễn phí) sau một trận thua: đang ra cổng
        self.leaving = False        # đã bấm Leave ở màn thua: chờ CLEAR / MVP / màn chọn Area
        self.retry_taps = 0         # số lần đã bấm Retry (có "Free") trong lượt
        self.retried = False        # đã Confirm (Free) ở popup Retry: lần thua sau chỉ bấm Leave
        self.confirm_taps = 0       # số lần đã bấm Confirm (Free) ở popup Retry
        self.portal_taps = 0        # số lần bấm Clear Portal mà chưa thấy popup
        self.pending_move = False   # đã bấm hướng của bước tuyến mà chưa xác nhận nhóm đã đi
        self.route = routes.RouteTracker(routes.ROUTES[(RELEASE_LABYRINTH, RELEASE_AREA)])
        self.result = None
        self.outcome = None
        self._cursor = None
        self._cursor_moved = 0.0
        self._pause = threading.Event()
        self.paused = False
        self.paused_secs = 0.0
        self.pause_start = None
        self.waiting = False
        self._shift = 0.0
        self.started = None
        self._recent = collections.deque(maxlen=RECENT_FRAMES)
        self._recent_at = 0.0
        os.makedirs(LOGS, exist_ok=True)
        self.run_id = f'{datetime.now():%Y%m%d_%H%M%S}'
        self.logfile = os.path.join(LOGS, f'run_{self.run_id}.log')

    # --- tiện ích (giống Auto Repeat Battle)
    def log(self, msg, level='info'):
        line = f'{datetime.now():%H:%M:%S} {msg}'
        try:
            with open(self.logfile, 'a', encoding='utf-8') as f:
                f.write(line + ('' if level == 'info' else f'  [{level}]') + '\n')
        except OSError:
            pass
        self.on_log(line, level)

    def trace(self, msg):
        try:
            with open(self.logfile, 'a', encoding='utf-8') as f:
                f.write(f'{datetime.now():%H:%M:%S.%f}'[:-3] + f' {msg}  [trace]\n')
        except OSError:
            pass

    def stop(self):
        self._stop.set()

    @property
    def stopping(self):
        return self._stop.is_set()

    def request_pause(self):
        if not self._pause.is_set():
            self._pause.set()
            self.log(t('log_pause_requested'))

    def resume(self):
        self._pause.clear()

    @property
    def pause_requested(self):
        return self._pause.is_set()

    def elapsed(self):
        if self.started is None:
            return 0.0
        now = time.time()
        paused = self.paused_secs + (now - self.pause_start if self.pause_start else 0.0)
        return now - self.started.timestamp() - paused

    def pause_point(self):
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
        self._stop.wait(1.0)

    def grab(self, timeout=15.0):
        deadline = time.time() + timeout
        while True:
            self.check_stop()
            if not self.win.alive():
                raise BotError(t('err_game_closed'))
            if self.win.minimized():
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
        since = time.time()
        pos = self.win.cursor_on_game()
        if pos != self._cursor:
            self._cursor, self._cursor_moved = pos, time.time()
        while self._cursor is not None and time.time() - self._cursor_moved < POINTER_STILL:
            self.check_stop()
            if time.time() - since > POINTER_TIMEOUT:
                raise BotError(t('err_pointer'))
            time.sleep(0.05)
            pos = self.win.cursor_on_game()
            if pos != self._cursor:
                self._cursor, self._cursor_moved = pos, time.time()

    def click(self, at, check, what, strict=True, spread=TAP_OFFSET):
        """Bấm chỉ khi ảnh chụp ngay trước đó vẫn đúng màn hình (`check(ảnh)`). `at`: điểm trên khung chuẩn, hoặc hằng
        (điểm, neo) (dời theo bố cục của chính ảnh vừa chụp)."""
        self.wait_pointer()
        img = self.grab()
        if not check(img):
            if not strict:
                return False
            raise BotError(t('err_screen_changed', what=what) + t('image', path=self.save_debug(img, 'screen_changed')))
        bx, by = point(img, at) if isinstance(at[1], str) else at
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
        if self.cfg.tap_delay:
            base = random.uniform(max(base, TAP_DELAY[0]), max(base, TAP_DELAY[0]) + TAP_JITTER)
        self._stop.wait(base)

    def wait_for(self, cond, timeout, interval=0.1):
        deadline = time.time() + timeout
        while True:
            img = self.grab()
            if cond(img):
                return img
            if time.time() > deadline:
                return None
            time.sleep(interval)

    def gone(self, still, timeout, hold=GONE_HOLD, tapped_on=None):
        """Chờ tới khi `still(ảnh)` sai liên tục `hold` giây (hoặc màn hình sang một màn đã biết khác). `tapped_on`: màn
        lúc bấm; còn đúng màn đó (popup đang mờ dần) thì không tính là đã sang màn khác (chạy thật 19/12)."""
        deadline = time.time() + timeout
        since = None
        while time.time() < deadline:
            img = self.grab()
            if still(img):
                since = None
            else:
                since = since or time.time()
                if self.vision.screen(img) not in (None, 'explore', tapped_on) or time.time() - since >= hold:
                    return True
            time.sleep(0.05)
        return False

    def act(self, at, still, what, spread=TAP_OFFSET, settle=SETTLE_DEFAULT, hold=GONE_HOLD, before_click=None,
            check=None, on_tap=None):
        """Bấm nút rồi chờ `still` hết đúng; vẫn còn thì bấm lại, tối đa ACT_ATTEMPTS lần, rồi dừng. `check`: điều kiện
        của ảnh ngay trước mỗi cú bấm (mặc định `still`); `on_tap`: gọi một lần, ngay sau cú bấm đầu tiên thật sự gửi đi.
        Trả về True nếu đã bấm ít nhất một lần."""
        check = check or still
        seen = []

        def click_check(img):
            if before_click:
                before_click(img)
            seen[:] = [self.vision.screen(img)]
            return check(img)

        self.pause(settle)
        tapped = False
        for _ in range(ACT_ATTEMPTS):
            if not self.click(at, click_check, what, strict=False, spread=spread):
                return tapped
            if not tapped and on_tap:
                on_tap()
            tapped = True
            if self.gone(still, ACT_RETRY, hold, seen[0]):
                return True
            self.trace(f'{what}: no change after {ACT_RETRY} s, retry')
        raise BotError(t('err_stuck', what=what, n=ACT_ATTEMPTS)
                       + t('image', path=self.save_debug(self.grab(), 'stuck')))

    def on_screen(self, name):
        return lambda im: self.vision.screen(im) == name

    def on_popup(self, kind):
        return lambda im: self.vision.popup(im) == kind

    def pass_clear(self):
        """CLEAR: chạm cho qua màn. Chữ CLEAR sau Stop Exploring là đủ biết Khu đã xong; dấu tích nhiệm vụ không xét
        (chạy lại Khu đã xong thì nhiệm vụ hiện xám, không có tích; chạy thật 19/12)."""
        is_clear = self.on_screen('clear')
        start = time.time()
        for i in range(CLEAR_TAPS):
            if self.wait_for(lambda im: not is_clear(im), CLEAR_FIRST if i == 0 else CLEAR_DELAY) is not None:
                # đo CLEAR_FIRST (mới 3 mẫu 19/12: cú bấm ở +0.63 s không ăn, ở +2.33 s ăn)
                self.trace(f'CLEAR gone {time.time() - start:.2f} s after the first look, {i} taps')
                return
            self.pause(0)
            if self.click(CLEAR_TAP, is_clear, t('what_clear'), strict=False):
                self.trace(f'CLEAR tap {i + 1} at +{time.time() - start:.2f} s')
        raise BotError(t('err_clear_stuck') + t('image', path=self.save_debug(self.grab(), 'clear_stuck')))

    def close_popups(self):
        v = self.vision
        is_popup = self.on_screen('tap_close')
        for _ in range(POPUP_TAPS):
            self.pause(SETTLE_DEFAULT)
            img = self.grab()
            at = v.tap_close_point(img) if is_popup(img) else None
            if at is None:
                return
            if self.click(at, is_popup, 'Tap to close', strict=False):
                self.wait_for(lambda im: not is_popup(im), ACTION_TIMEOUT)
        raise BotError(t('err_popup_stuck') + t('image', path=self.save_debug(self.grab(), 'popup_stuck')))

    def read_morale(self):
        """Đọc morale hai lần liền nhau (ô morale có hiệu ứng khi đổi số); khớp nhau mới tính."""
        last = None
        for _ in range(6):
            value = self.vision.morale(self.grab())
            if value is not None and value == last:
                if value != self.morale:
                    self.morale = value
                    self.on_update(self)
                return value
            last = value
            self._stop.wait(0.15)
        return None

    # --- popup 2 nút
    def handle_popup(self, img):
        kind = self.vision.popup(img)
        still = self.on_popup(kind)
        if kind == 'other':
            raise BotError(t('err_unknown_popup') + t('image', path=self.save_debug(img, 'unknown_popup')))
        if kind == 'camping' and self.cfg.camp and not self.camped and not self.exiting:
            self.camped = True
            self.log(t('log_camp'))
            self.act(POPUP_CONFIRM, still, 'Confirm')
        elif kind == 'waypoint' and self.exiting and self.pin_tapped and self.vision.waypoint_confirm(img):
            # chỉ popup Waypoint do chính tool mở (vừa bấm cột mốc Area 2), và nút phải đúng là "Confirm" trên ảnh ngay
            # trước cú bấm; chờ popup đi thì chỉ xét popup Waypoint (chữ "Confirm" mờ trước khi popup mờ hết)
            self.pin_tapped = False
            self.act(POPUP_CONFIRM, still, 'Confirm', check=lambda im: still(im) and self.vision.waypoint_confirm(im),
                     on_tap=lambda: self.log(t('log_waypoint')))
        elif kind == 'portal' and (self.exiting or self.route.done):
            self.portal_taps = 0
            self.log(t('log_portal'))
            self.act(POPUP_CONFIRM, still, 'Stop Exploring')
            self.left_labyrinth = True
        else:                       # popup không định mở (ví dụ Clear Portal giữa tuyến): Cancel
            if self.wait_for(lambda im: not still(im), FADE_WAIT) is not None:
                return              # popup đang mờ dần sau cú Confirm (chạy thật 19/12): không bấm Cancel
            self.act(POPUP_CANCEL, still, 'Cancel', on_tap=lambda: self.log(t('log_popup_cancel', kind=kind)))

    # --- ngã rẽ theo tuyến
    def stable_compass(self, options):
        """Chờ các nút hướng giữ nguyên JUNCTION_STABLE giây (1 nút: JUNCTION_STABLE_SINGLE; tối đa JUNCTION_WAIT).
        Trả về (ảnh, nút, ổn định?) mới nhất."""
        v = self.vision
        since, deadline = time.time(), time.time() + JUNCTION_WAIT
        while True:
            self._stop.wait(0.15)
            img = self.grab()
            now = v.compass(img) if v.screen(img) == 'explore' else {}
            if set(now) != set(options):
                options, since = now, time.time()
            need = JUNCTION_STABLE_SINGLE if len(options) == 1 else JUNCTION_STABLE
            if options and time.time() - since >= need:
                return img, options, True
            if time.time() > deadline:
                return img, options, False

    def route_unexpected(self, img, ways, expected):
        raise BotError(t('err_route_unexpected', dirs=routes.dirs_text(ways), expected=expected)
                       + t('image', path=self.save_debug(img, 'route_unexpected')))

    def at_junction(self, img, options):
        v, route = self.vision, self.route
        img, options, stable = self.stable_compass(options)
        if not options or not stable:
            # la bàn chưa đứng yên: xem lại ở vòng sau; nút hướng cứ hiện / mất mãi quá EXPLORE_STUCK giây thì dừng
            self.unsettled_since = self.unsettled_since or time.time()
            if time.time() - self.unsettled_since > EXPLORE_STUCK:
                raise BotError(t('err_junction_unsettled', secs=f'{EXPLORE_STUCK:.0f}')
                               + t('image', path=self.save_debug(img, 'stuck_junction')))
            return
        self.unsettled_since = None
        if self.pending_move and not route.done:
            # đã bấm hướng mà chưa thấy nhóm đi (truyện / trận chen vào): bộ nút của bước kế = đã đi
            ways = frozenset(options)
            nxt = route.steps[route.index + 1].ways if route.index + 1 < route.total else None
            if ways != route.step.ways and (ways == nxt or (nxt is None and v.portal_label(img) is not None)):
                self.trace(f'route step {route.index + 1}: move confirmed at the next junction')
                self.advance_route()
            elif ways == route.step.ways:
                self.pending_move = False            # vẫn ở ngã rẽ cũ: cú bấm chưa ăn, bấm lại
        if route.done:
            self.portal_room(img, options)
            return
        try:
            step = route.check(options)
        except routes.RouteUnexpected as e:
            self.route_unexpected(img, e.ways, routes.dirs_text(e.expected or ()))
        if step.npc and self.npc_checked != route.index:
            self.npc_checked = route.index
            name = v.npc_name(img)                   # chỉ ghi nhật ký: tài khoản đã qua Area 1 có thể không còn NPC
            if name != _title_text_key(step.npc):
                self.trace(f'route step {route.index + 1}: expected NPC {step.npc}, read {name!r}')
        morale = self.read_morale()
        if (self.cfg.camp and not self.camped and morale is not None and morale <= self.cfg.camp_morale
                and self.tent_fails < TENT_TRIES and self.tent_at != self.steps):
            self.click(TENT, lambda im: v.screen(im) == 'explore', t('what_tent'), strict=False, spread=(8, 8))
            if self.wait_for(lambda im: v.popup(im) == 'camping', TENT_WAIT) is None:
                # 03/12: vừa hết trận boss / cảnh truyện thì nút trại chưa nhận bấm -> thử lại ở chỗ dừng kế
                self.tent_fails, self.tent_at = self.tent_fails + 1, self.steps
                self.log(t('log_tent_unavailable'), 'warn')
            return
        if step.talk:
            bubble = v.npc_bubble(img)
            if route.wants_talk(bubble is not None):
                self.talk(bubble)
                return
            if bubble is not None and not self.talk_warned:
                self.talk_warned = True
                if self.talk_sent:           # "bấm 3 lần mà không mở": chỉ khi đã thật sự bấm
                    self.log(t('log_npc_no_new_talk', what=step.npc))
                else:
                    self.trace(f'{step.npc}: bubble never held still for a tap, going on')
        self.go(step, options, morale)

    def skipped_tap(self, what, why):
        """Ảnh ngay trước cú bấm không qua kiểm tra (mục tiêu còn dịch / đã mất): không bấm, không tính một lần bấm, xem lại
        ở vòng sau. Trả về True khi đã bỏ qua liên tục quá EXPLORE_STUCK giây cho cùng mục tiêu."""
        self.trace(f'{what}: {why} before the tap, not tapped')
        if self.skip_since is None or self.skip_since[0] != what:
            self.skip_since = (what, time.time())
        return time.time() - self.skip_since[1] > EXPLORE_STUCK

    def talk(self, bubble):
        v, route = self.vision, self.route
        x, y = bubble
        why = []

        def same_bubble(live):
            if v.screen(live) != 'explore' or v.popup(live) is not None:
                why[:] = ['screen changed']
                return False
            now = v.npc_bubble(live)
            why[:] = ['bubble gone' if now is None else f'bubble moved ({now[0] - x:+.0f}, {now[1] - y:+.0f})']
            return now is not None and abs(now[0] - x) <= 8 and abs(now[1] - y) <= 8

        self.pause(SETTLE_DEFAULT)
        if not self.click((x + NPC_TAP_DX, min(BASE_H - 30, y + NPC_TAP_DY)), same_bubble, route.step.npc or 'NPC',
                          strict=False, spread=(6, 6)):
            if self.skipped_tap(route.step.npc or 'NPC', why[0] if why else 'check failed'):
                self.skip_since = None
                route.talked()               # bong bóng cứ dịch mãi: tính một lần, hết lượt thì đi tiếp như bấm không ăn
            return
        self.skip_since = None
        self.talk_sent = True
        route.talked()
        self.log(t('log_talk_npc'))
        # Steam 19/12, n=14: cú đầu không bao giờ mở hội thoại (Aither chỉ quay lại, bong bóng dịch), cú thứ hai mở trong
        # 0,15 s; routes.TALK_TRIES = 4 để còn dư hai lượt
        self.wait_for(lambda im: not same_bubble(im), ACT_RETRY)

    def go(self, step, options, before):
        """Bấm hướng của bước tuyến; bước chỉ tăng khi nhóm thật sự đi (la bàn biến mất, morale đổi hoặc vào trận).
        `before`: morale vừa đọc ở ngã rẽ (at_junction), không đọc lại."""
        v, route = self.vision, self.route
        d = step.go
        self.log(t('log_route_step', n=route.index + 1, total=route.total, dir=d))

        def same(im):
            return v.screen(im) == 'explore' and set(v.compass(im)) == set(options)

        for tap in range(DIRECTION_TAPS):
            self.pause(SETTLE_DEFAULT)
            if not self.click(options[d], same, d, strict=False, spread=COMPASS_SPREAD):
                # la bàn đổi trước cú bấm: xem lại ở vòng sau (đã bấm lần trước thì chờ xác nhận nhóm đã đi)
                self.pending_move = self.pending_move or tap > 0
                return
            moved = self.moved(options, before)
            if moved is None:
                self.pending_move = True             # màn khác chen vào (truyện, popup): xác nhận ở ngã rẽ / trận kế
                return
            if moved:
                self.advance_route()
                return
            self.trace(f'{d}: no change after {ACT_RETRY} s')
        raise BotError(t('err_stuck', what=d, n=DIRECTION_TAPS) + t('image', path=self.save_debug(self.grab(), 'stuck')))

    def advance_route(self):
        self.route.advance()
        self.pending_move = False
        self.skip_since = None
        self.steps += 1
        self.on_update(self)

    def moved(self, options, before):
        """True: nhóm đã đi (la bàn biến mất liên tục MOVE_HOLD giây, morale đổi, hoặc vào trận); False: vẫn đứng đó;
        None: màn khác chen vào."""
        v = self.vision
        deadline = time.time() + ACT_RETRY
        since = None
        while time.time() < deadline:
            img = self.grab()
            s = v.screen(img)
            if s == 'battle':
                return True
            if s == 'explore':
                now = v.morale(img)
                if before is not None and now is not None and now != before:
                    return True
                if v.compass(img):
                    since = None
                else:
                    since = since or time.time()
                    if time.time() - since >= MOVE_HOLD:
                        return True
            elif s is not None:
                return None
            time.sleep(0.05)
        return False

    def portal_room(self, img, options):
        """Hết tuyến: ngã rẽ phải là phòng Clear Portal (nhãn trên cổng). Không thấy nhãn trong PORTAL_WAIT giây: dừng."""
        if self.vision.portal_label(img) is None:
            img = self.wait_for(lambda im: self.vision.portal_label(im) is not None, PORTAL_WAIT)
            if img is None:
                self.route_unexpected(self.grab(), options, 'Clear Portal')
        self.tap_portal(img)

    def tap_portal(self, img):
        v = self.vision
        x, y = v.portal_label(img)
        why = []

        def same_portal(live):
            if v.screen(live) != 'explore' or v.popup(live) is not None:
                why[:] = ['screen changed']
                return False
            now = v.portal_label(live)
            why[:] = ['label gone' if now is None else f'label moved ({now[0] - x:+.0f}, {now[1] - y:+.0f})']
            # nhãn nhấp nhô lên xuống (Steam 19/12, 13 lượt: lệch dọc -18..+14, ngang 0); điểm bấm là thân cổng dưới nhãn
            return now is not None and abs(now[0] - x) <= 8 and abs(now[1] - y) <= LABEL_BOB

        if self.portal_taps >= ACT_ATTEMPTS:
            raise BotError(t('err_stuck', what='Clear Portal', n=ACT_ATTEMPTS)
                           + t('image', path=self.save_debug(img, 'stuck')))
        self.pause(SETTLE_DEFAULT)
        if not self.click((x, min(BASE_H - 30, y + LABEL_TAP_DY)), same_portal, 'Clear Portal', strict=False,
                          spread=(10, 10)):
            # nhãn còn trôi theo camera (chạy thật 19/12: lệch 16 px ngay lúc tới phòng): không tính một lần bấm
            if self.skipped_tap('Clear Portal', why[0] if why else 'check failed'):
                raise BotError(t('err_target_moving', what=t('obj_lbl_portal'), secs=f'{EXPLORE_STUCK:.0f}')
                               + t('image', path=self.save_debug(self.grab(), 'stuck')))
            return
        self.skip_since = None
        self.portal_taps += 1
        self.log(t('log_object', what=t('obj_lbl_portal')))
        if self.wait_for(lambda im: v.popup(im) == 'portal', ACTION_TIMEOUT) is None:
            self.trace('Clear Portal: no popup after the tap')

    # --- thua: Retry (miễn phí) một lần, rồi ra cổng; không có "Free" hoặc thua lần nữa: Leave
    def handle_defeat(self, img):
        v = self.vision
        if self.retried and self.wait_for(lambda im: v.screen(im) != 'defeat', FADE_WAIT) is not None:
            return                  # màn thua còn mờ dần sau Confirm (Free) (chạy thật 19/12): chưa phải thua lần hai
        if v.retry_free(img) and not self.retried:
            if self.retry_taps >= ACT_ATTEMPTS:
                raise BotError(t('err_stuck', what='Retry', n=ACT_ATTEMPTS)
                               + t('image', path=self.save_debug(img, 'stuck')))

            def free(live):
                return v.screen(live) == 'defeat' and v.retry_free(live)

            # "Free" phải còn trên ảnh chụp ngay trước cú bấm; mất thì không bấm, vòng sau sẽ bấm Leave
            self.pause(SETTLE['mvp'])
            if self.click(RETRY, free, 'Retry', strict=False, spread=RETRY_SPREAD):
                self.retry_taps += 1
                self.wait_for(lambda im: v.screen(im) != 'defeat', ACT_RETRY)
            return
        self.leave(img)

    def leave(self, img):
        v = self.vision

        def can_leave(live):
            return (v.screen(live) == 'defeat' and v.leave_ok(live)
                    and (self.retried or not v.retry_free(live)))

        def tapped():
            # chỉ khi cú Leave thật sự gửi đi (màn thua mờ dần trước cú bấm thì không, chạy thật 19/12)
            if not self.leaving:
                self.leaving = True
                self.log(t('log_leave_paid' if self.retried else 'log_leave_no_free_retry'), 'warn')

        self.act(LEAVE, can_leave, 'Leave', spread=LEAVE_SPREAD, settle=SETTLE['mvp'], on_tap=tapped)

    def handle_retry_popup(self, img):
        """Popup xác nhận Retry: Confirm chỉ khi tool vừa bấm Retry (có "Free") và nút Confirm ghi "Free"; không thì
        Cancel và dừng (không bao giờ tốn Skystone)."""
        v = self.vision
        still = self.on_screen('retry_popup')
        if not (self.retry_taps and not self.retried and v.retry_pop_free(img)):
            self.act(RETRY_POP_CANCEL, still, 'Cancel', spread=RETRY_POP_CANCEL_SPREAD)
            raise BotError(t('err_retry_not_free') + t('image', path=self.save_debug(img, 'retry_not_free')))
        if self.confirm_taps >= ACT_ATTEMPTS:
            raise BotError(t('err_stuck', what='Confirm (Free)', n=ACT_ATTEMPTS)
                           + t('image', path=self.save_debug(img, 'stuck')))

        def free(live):
            return still(live) and v.retry_pop_free(live)

        self.pause(SETTLE_DEFAULT)
        if not self.click(RETRY_POP_CONFIRM, free, 'Confirm (Free)', strict=False, spread=RETRY_POP_CONFIRM_SPREAD):
            return                                   # "Free" mất trước cú bấm: vòng sau sẽ Cancel và dừng
        self.confirm_taps += 1
        if self.wait_for(lambda im: v.screen(im) != 'retry_popup', ACT_RETRY) is None:
            return                                   # popup vẫn còn: vòng sau bấm lại (vẫn chỉ khi còn chữ "Free")
        self.retried = self.exiting = True
        self.log(t('log_retry'), 'warn')
        # màn thua còn mờ dần sau Confirm (Free) (chạy thật 19/12: 0.98 s, n=1): chờ nó đi ở đây, không coi là thua lần hai
        start = time.time()
        gone = self.wait_for(lambda im: v.screen(im) != 'defeat', FADE_WAIT) is not None
        self.trace(f'defeat fade after Confirm (Free): {time.time() - start:.2f} s' + ('' if gone else ', still up'))

    def head_for_exit(self, img):
        """Đã Retry: phòng có Clear Portal thì bấm cổng; không thì tắt Auto (nhóm không tự đi vào trận cũ) rồi mở bản đồ."""
        v = self.vision
        if v.portal_label(img) is not None:
            self.tap_portal(img)
            return
        self.set_auto(False)
        self.log(t('log_open_map'))
        self.act(MINIMAP_TAP, lambda im: v.screen(im) == 'explore', t('what_minimap'), spread=(6, 6))

    def handle_map(self, img):
        """Bản đồ lớn: không ra cổng thì đóng; đang ra cổng thì bấm cột mốc cổng ban đầu (phải trắng, không bị nút hướng
        đè; chỉ bấm, không kéo). Không thấy cột mốc đó: dừng, không bấm gì."""
        v = self.vision
        is_map = self.on_screen('map')
        if not self.exiting:
            self.act(MAP_CLOSE, is_map, 'Close')
            return
        pin = v.start_pin(img)
        self.map_failures += 1
        if pin is None or self.map_failures > MAP_FAILURES:
            raise BotError(t('err_no_exit') + t('image', path=self.save_debug(img, 'no_exit')))

        def same_pin(live):
            now = v.start_pin(live) if is_map(live) else None
            return now is not None and abs(now[0] - pin[0]) <= 4 and abs(now[1] - pin[1]) <= 4

        self.pause(SETTLE_DEFAULT)
        if not self.click(pin, same_pin, t('what_start_pin'), strict=False, spread=(4, 4)):
            return
        self.pin_tapped = True
        if self.wait_for(lambda im: v.screen(im) != 'map', 4.0) is None:
            # đang đứng ngay ở phòng cổng đầu (không cần dịch chuyển): đóng bản đồ, tìm Clear Portal trong phòng
            self.pin_tapped = False
            self.log(t('log_pin_no_popup'), 'warn')
            self.act(MAP_CLOSE, is_map, 'Close')

    # --- nút Auto
    def auto_spinning(self):
        """Nút Auto trong mê cung đang bật (biểu tượng quay)?"""
        a = self.vision.auto_icon(self.grab())
        self._stop.wait(0.3)
        b = self.vision.auto_icon(self.grab())
        if a.shape != b.shape or float(np.abs(b - a).mean()) < AUTO_SPIN:
            return False
        self._stop.wait(0.3)
        c = self.vision.auto_icon(self.grab())
        return c.shape == b.shape and float(np.abs(c - b).mean()) >= AUTO_SPIN

    def set_auto(self, on):
        """Bật / tắt nút Auto trong mê cung (bấm khi đang khác trạng thái muốn). True nếu đã bấm."""
        ok = lambda im: self.vision.screen(im) == 'explore' and self.vision.topbar_ok(im)
        if not ok(self.grab()) or self.auto_spinning() == on or not ok(self.grab()):
            return False
        self.log(t('log_auto_on' if on else 'log_auto_off'))
        tapped = self.click(AUTO_BTN, ok, 'Auto', strict=False, spread=(3, 3))
        self._stop.wait(0.8)
        return tapped

    def entry_auto_on(self):
        """Vừa vào mê cung: chờ thanh nút hiện, rồi bật Auto (game tự đi tới ngã rẽ)."""
        deadline = time.time() + ENTRY_TOPBAR_WAIT
        while time.time() < deadline and not self.vision.topbar_ok(self.grab()):
            self._stop.wait(0.2)
            self.check_stop()
        for _ in range(2):
            if not self.set_auto(True):              # không bấm = Auto đã bật (hoặc không xem được)
                break
        self.auto_checked = time.time()

    def handle_camp(self, s, img):
        v = self.vision
        if s == 'camp_scene':
            bubbles = v.camp_bubbles(img)
            if not bubbles:                            # hết lượt nói chuyện: game tự đưa về mê cung
                self.camp_empty_since = self.camp_empty_since or time.time()
                if time.time() - self.camp_empty_since > STATIC_LIMIT:
                    raise BotError(t('err_camp_no_talk', secs=f'{STATIC_LIMIT:.0f}')
                                   + t('image', path=self.save_debug(img, 'camp_no_talk')))
                return
            self.camp_empty_since = None
            left = [b for b in bubbles if all(abs(b[0] - x) > 25 for x in self.camp_skipped)]
            if not left:                               # mọi nhân vật còn lại đều không có chủ đề 3 mũi tên lên
                self.log(t('log_camp_leave'), 'warn')
                self.act(CAMP_BACK, self.on_screen('camp_scene'), 'Back', spread=(6, 4))
                return
            x, y = left[0]
            self.camp_hero_x = x
            self.pause(SETTLE_DEFAULT)
            self.click((x, y + CAMP_BUBBLE_DY), self.on_screen('camp_scene'), t('what_hero'), strict=False,
                       spread=(6, 6))
            self.wait_for(lambda im: v.screen(im) != 'camp_scene', ACT_RETRY)
        elif s == 'camp_topic':
            self.pause(0.4)                            # hàng mũi tên hiện sau tiêu đề một chút
            img = self.grab()
            at = v.camp_topic(img)
            if at is None:
                self.log(t('log_no_good_topic'), 'warn')
                if self.camp_hero_x is not None:
                    self.camp_skipped.append(self.camp_hero_x)
                self.act(CAMP_TOPIC_BACK, self.on_screen('camp_topic'), 'Back', spread=(6, 4))
                return
            self.act(at, self.on_screen('camp_topic'), t('what_topic'), spread=(20, 6))
        else:                                          # lời thoại: chạm để chạy tiếp
            self.pause(0.4)
            self.click(DIALOG_TAP, self.on_screen('camp_dialog'), t('what_dialog'), strict=False, spread=(30, 10))
            self._stop.wait(0.5)

    # --- vòng chạy
    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    @staticmethod
    def _small(img):
        return cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (240, 135), interpolation=cv2.INTER_AREA).astype(
            np.int16)

    def _require_labyrinth(self, img, screen):
        """Tên mê cung (OCR) phải là Tirel Castle in Chaos và tên Area là Hall of Silence; không thì dừng trước mọi cú
        bấm. Không tin cài đặt: bản này chỉ chạy đúng một Area."""
        actual = self.vision.labyrinth_id(img, screen) if screen in LABYRINTH_TITLE_REGIONS else None
        if actual != RELEASE_LABYRINTH or not self.vision.area_ok(img, screen):
            if actual in LABYRINTH_CHOICES and actual != RELEASE_LABYRINTH:
                raise LabyrinthMismatch(t('err_labyrinth_mismatch', expected=LABYRINTH_CHOICES[RELEASE_LABYRINTH],
                                 actual=LABYRINTH_CHOICES[actual]))
            raise BotError(t('err_labyrinth_unverified', expected=t('route_scope')))
        return actual

    def _entry_action(self, at, screen, img, what):
        # Tên chưa đọc được (vd. dải chat che tiêu đề): đọc lại trên ảnh mới tối đa TITLE_REREAD giây rồi mới dừng.
        # Đọc ra mê cung khác thì dừng ngay.
        deadline = time.time() + TITLE_REREAD
        while True:
            try:
                self._require_labyrinth(img, screen)
                title = self.vision.labyrinth_title_key(img, screen)
                area = self.vision.area_key(img, screen)
                if title is None or area is None:
                    raise BotError(t('err_labyrinth_unverified', expected=t('route_scope')))
                break
            except LabyrinthMismatch:
                raise
            except BotError:
                if time.time() > deadline:
                    raise
            self._stop.wait(0.3)
            self.check_stop()
            img = self.grab()
            if self.vision.screen(img) != screen:      # màn đổi trong lúc đọc lại: dừng, không bấm gì (SPEC §7.1)
                raise BotError(t('err_entry_screen_changed'))
        still = self.on_screen(screen)

        def verify_fresh(live):
            # OCR can take longer than a capture. Never click against the older frame used for OCR, or accept a new
            # title using a stale result.
            if not still(live):
                raise BotError(t('err_entry_screen_changed'))
            if not same_key(self.vision.labyrinth_title_key(live, screen), title) or \
                    not same_key(self.vision.area_key(live, screen), area):
                raise BotError(t('err_labyrinth_unverified', expected=t('route_scope')))
            self.check_stop()

        if screen == 'team':
            # A sent Start can consume a run. Never re-send it when the outgoing Team screen flashes again during loading.
            self.pause(SETTLE_DEFAULT)

            def can_start(live):
                verify_fresh(live)
                return True

            self.click(at, can_start, what)
        else:
            self.act(at, still, what, before_click=verify_fresh)

    def _mark_activity(self):
        if not self._on_activity:
            return
        # usage_stats.record tự bỏ qua khi đã gửi hôm nay hoặc lỗi chưa quá 15 phút: chỉ báo lại mỗi 15 phút
        now = time.time()
        if now < self._activity_next:
            return
        self._activity_next = now + ACTIVITY_RETRY
        try:
            self._on_activity('emulator' if getattr(self.win, 'via_adb', False) else 'steam')
        except Exception:
            pass

    def _finish(self):
        """Đã về màn chọn Area sau CLEAR / MVP: kết quả của lượt (theo việc đã Retry / bấm Leave, không theo số trận thua:
        một trận thua có thể đếm hai lần khi nhóm đi thẳng vào trận cũ)."""
        if self.leaving:
            if self.retried:                           # đã Retry miễn phí, thua lần nữa: Leave
                raise Finished(t('done_lost_twice'), 'failed')
            raise Finished(t('done_lost_no_free_retry'), 'failed')   # thua lần đầu mà Retry không miễn phí: Leave
        if self.exiting:                               # đã Retry miễn phí rồi ra qua Clear Portal
            raise Finished(t('done_lost_left'), 'stopped')
        if not self.route.done:                         # về màn chọn Area khi chưa đi hết tuyến
            raise Finished(t('err_route_not_finished'), 'failed')
        raise Finished(t('done_exit', battles=self.battles, morale=self.morale))

    def _loop(self):
        v = self.vision
        img = self.grab()
        first = v.screen(img)
        if first not in ('area_select', 'team', 'auto_assign'):
            # chỉ bắt đầu ở màn chọn Area / xếp đội (xác minh được Tirel Area 1 trước mọi cú bấm)
            raise BotError(t('err_not_ready') + t('image', path=self.save_debug(img, 'not_ready')))
        if first != 'auto_assign':
            # tên mê cung bị che một lúc (dải chat / thông báo triệu hồi, BlueStacks 19/12): đọc lại tối đa TITLE_REREAD giây
            deadline = time.time() + TITLE_REREAD
            while True:
                try:
                    self._require_labyrinth(img, first)
                    break
                except LabyrinthMismatch:
                    raise
                except BotError:
                    if time.time() > deadline:
                        raise
                self._stop.wait(0.3)
                self.check_stop()
                img = self.grab()
                first = v.screen(img)
                if first not in ('area_select', 'team'):
                    raise BotError(t('err_not_ready') + t('image', path=self.save_debug(img, 'not_ready')))
        self.log(t('route_scope'))
        self.tent_fails, self.tent_at = 0, None
        self.camp_skipped, self.camp_hero_x = [], None
        self.npc_checked, self.talk_warned, self.talk_sent = None, False, False
        self.unsettled_since, self.camp_empty_since = None, None
        self.skip_since = None          # (mục tiêu, lúc) lần đầu bỏ qua cú bấm vì ảnh kiểm tra không qua (skipped_tap)
        self.pin_tapped, self.map_failures = False, 0
        self.entry_check = True         # lần đầu thấy mê cung sau khi vào: bật Auto trước
        battle_auto_at, battle_auto_streak, battle_auto_taps = 0.0, 0, 0
        self.auto_checked = 0.0
        self.left_labyrinth, self.entered = False, False
        in_battle, battle_started = False, time.time()
        ref, still_since, known_at = None, time.time(), time.time()
        conn_since, conn_tapped, last_conn_frame = None, 0.0, None
        explore_since, assign_since, tutorial_at, tutorial_taps = None, None, None, 0
        last_screen = 'start'
        team_loading_until, team_loading_screen = None, None
        while True:
            img = self.grab()
            shift, self._shift = self._shift, 0.0
            if shift:
                still_since, known_at, battle_started = still_since + shift, known_at + shift, battle_started + shift
                conn_since = conn_since and conn_since + shift
                assign_since = assign_since and assign_since + shift
                if team_loading_until is not None:
                    team_loading_until += shift
                ref = None
                self.unsettled_since, self.camp_empty_since = None, None
            s = v.screen(img)
            if team_loading_until is not None:
                if s == 'auto_assign':
                    # Start không chạy (đội Labyrinth còn trống): người chơi tự xếp đội rồi tool bấm Start lại
                    team_loading_until, team_loading_screen, self.entered = None, None, False
                elif time.monotonic() >= team_loading_until:
                    raise BotError(t('err_team_entry_timeout', secs=f'{TEAM_ENTRY_TIMEOUT:g}'))
                elif s in TEAM_ENTRY_SCREENS and s == team_loading_screen:
                    team_loading_until, team_loading_screen = None, None
                    self.trace(f'confirmed entry on {s}')
                    self.log(t('log_entered'))
                    self._mark_activity()
                else:
                    team_loading_screen = s
                    time.sleep(LOOP_SLEEP)
                    continue
            if s != 'connection':
                last_conn_frame = None
            if s != last_screen:
                self.trace(f'screen {s}')
                last_screen = s
            if s is not None:
                known_at = time.time()
            if s != 'explore':
                explore_since, self.unsettled_since = None, None
            if s not in (None, 'explore'):
                self.skip_since = None          # chuỗi bỏ qua chỉ tính liên tục trong mê cung (không mang qua popup / trận)
            if s != 'camp_scene':
                self.camp_empty_since = None
            if s in ('team', 'explore', 'battle'):
                assign_since = None             # người chơi đã xếp đội xong
            if tutorial_at is not None and s not in (None, 'tutorial', 'story_skip', 'popup'):
                tutorial_at, tutorial_taps = None, 0     # Skip Tutorial xong (popup xác nhận đã qua)
            small = self._small(img)
            if ref is None or small.shape != ref.shape or np.abs(small - ref).mean() > STILL_DIFF:
                ref, still_since = small, time.time()
            if conn_since and s not in (None, 'connection'):
                conn_since = None
                self.log(t('log_reconnected'))
            if in_battle and s not in ('battle', None, 'skip', 'story_skip', 'connection', 'retry_popup'):
                in_battle = False
                if s == 'defeat':
                    self.losses += 1
                    self.log(t('log_battle_lost', n=self.battles + 1,
                               secs=f'{time.time() - battle_started:.0f}'), 'warn')
                else:
                    self.battles += 1
                    self.log(t('log_battle_won', n=self.battles, secs=f'{time.time() - battle_started:.0f}'), 'win')
                    self.auto_checked = 0.0          # hết trận: xem lại nút Auto của mê cung ngay
                self.on_update(self)
                if s == 'explore':
                    morale = self.read_morale()
                    if morale is not None:
                        self.log(t('log_morale', morale=morale))
            if in_battle and time.time() - battle_started > self.cfg.battle_timeout_min * 60:
                # trong trận, hoặc màn lạ ngay sau trận (giới hạn màn lạ không tính lúc in_battle): vẫn có giới hạn
                raise BotError(t('err_battle_timeout', mins=f'{self.cfg.battle_timeout_min:g}')
                               + t('image', path=self.save_debug(img, 'battle_timeout')))
            if s == 'connection' and last_conn_frame is not True:
                last_conn_frame = True          # một khung chuyển cảnh tối cũng giống dải mất kết nối: chờ khung kế
            elif s == 'connection':
                if not conn_since:
                    conn_since = time.time()
                    self.log(t('log_connection_lost'), 'warn')
                if time.time() - conn_since > CONNECTION_WAIT:
                    raise BotError(t('err_connection', secs=f'{CONNECTION_WAIT:.0f}')
                                   + t('image', path=self.save_debug(img, 'connection')))
                if time.time() - conn_tapped > CONNECTION_RETAP:
                    self.click((CONNECTION_TAP, 'C'), v.is_connection_error, t('what_reconnect'), strict=False)
                    conn_tapped = time.time()
            elif s == 'skip':
                self.log(t('log_skip_button'))
                self.act(v.skip_point(img), self.on_screen('skip'), 'Skip', spread=STORY_SPREAD)
            elif s == 'story_skip':
                self.act(SKIP_CONFIRM, self.on_screen('story_skip'), 'Confirm')
            elif s == 'tutorial':
                # bấm Skip Tutorial; nút vẫn còn sau ACT_RETRY giây (cú bấm không ăn) thì bấm lại, tối đa ACT_ATTEMPTS lần
                if tutorial_at is None or time.time() - tutorial_at > ACT_RETRY:
                    if tutorial_taps >= ACT_ATTEMPTS:
                        raise BotError(t('err_stuck', what='Skip Tutorial', n=ACT_ATTEMPTS)
                                       + t('image', path=self.save_debug(img, 'stuck')))
                    if tutorial_at is None:
                        self.log(t('log_skip_tutorial'))
                    self.pause(SETTLE_DEFAULT)
                    if self.click(v.skip_tutorial_point(img), self.on_screen('tutorial'), 'Skip Tutorial',
                                  strict=False, spread=STORY_SPREAD):
                        tutorial_at, tutorial_taps = time.time(), tutorial_taps + 1
            elif s == 'popup':
                self.handle_popup(img)
            elif s == 'auto_assign':
                # Đội Labyrinth còn trống: không bấm gì (không Cancel, không Confirm), chờ người chơi tự xếp đội
                if assign_since is None:
                    assign_since = time.time()
                    self.log(t('log_set_team'), 'warn')
                elif time.time() - assign_since > AUTO_ASSIGN_WAIT:
                    raise BotError(t('err_assign_timeout', secs=f'{AUTO_ASSIGN_WAIT:.0f}')
                                   + t('image', path=self.save_debug(img, 'auto_assign')))
            elif assign_since is not None and s is None:
                # người chơi đang xếp đội (màn quản lý đội...): chờ tới khi màn xếp đội quay lại, tối đa AUTO_ASSIGN_WAIT
                if time.time() - assign_since > AUTO_ASSIGN_WAIT:
                    raise BotError(t('err_assign_timeout', secs=f'{AUTO_ASSIGN_WAIT:.0f}')
                                   + t('image', path=self.save_debug(img, 'auto_assign')))
            elif s == 'tap_close':
                self.close_popups()
            elif s == 'defeat':
                self.handle_defeat(img)
            elif s == 'retry_popup':
                self.handle_retry_popup(img)
            elif s == 'battle':
                if not in_battle:
                    in_battle, battle_started = True, time.time()
                    battle_auto_at, battle_auto_streak, battle_auto_taps = 0.0, 0, 0
                    self.log(t('log_battle', n=self.battles + 1))
                    if self.pending_move and not self.route.done:
                        self.trace(f'route step {self.route.index + 1}: move confirmed by a battle')
                        self.advance_route()
                # Auto bật trong mọi trận (cả lúc đang ra cổng): nút Auto tắt 2 lần liền thì bấm
                if battle_auto_taps < BATTLE_AUTO_TAPS and time.time() - battle_auto_at >= BATTLE_AUTO_EVERY:
                    battle_auto_at = time.time()
                    at = v.battle_auto_off_point(img)
                    battle_auto_streak = battle_auto_streak + 1 if at else 0
                    if at and battle_auto_streak >= 2:
                        if self.click(at, lambda im: v.battle_auto_off_point(im) is not None, 'Auto', strict=False,
                                      spread=BATTLE_AUTO_SPREAD):
                            battle_auto_taps += 1
                            self.log(t('log_auto_on'))
                        battle_auto_streak = 0
            elif s == 'explore' and self.exiting:
                self.entered = True
                self._mark_activity()
                self.head_for_exit(img)
            elif s == 'explore' and self.entry_check:
                self.entry_check = False
                self.entered = True
                self._mark_activity()
                self.entry_auto_on()
                still_since = time.time()
            elif s == 'explore':
                self.entered = True
                self._mark_activity()
                if time.time() - self.auto_checked >= AUTO_CHECK_EVERY:
                    self.auto_checked = time.time()
                    self.set_auto(True)                 # Auto bật: game tự đi tới ngã rẽ kế
                    continue
                if (self.pending_move and self.route.index == self.route.total - 1
                        and v.portal_label(img) is not None):
                    self.trace('route: last move confirmed by the Clear Portal label')
                    self.advance_route()
                options = v.compass(img)
                if options:
                    explore_since = None
                    if self.pause_point():
                        ref, still_since, known_at = None, time.time(), time.time()
                        continue
                    self.at_junction(img, options)
                    still_since = time.time()
                elif self.route.done and v.portal_label(img) is not None:
                    self.tap_portal(img)
                else:
                    explore_since = explore_since or time.time()
                    if time.time() - explore_since > EXPLORE_STUCK:
                        raise BotError(t('err_static', secs=f'{EXPLORE_STUCK:.0f}')
                                       + t('image', path=self.save_debug(img, 'stuck_explore')))
            elif s == 'map':
                self.handle_map(img)
            elif s in ('camp_scene', 'camp_topic', 'camp_dialog'):
                self.handle_camp(s, img)
            elif s == 'clear':
                self.pass_clear()
            elif s == 'mvp':
                self.log(t('log_cleared'), 'win')
                self.act(MVP_CONFIRM, self.on_screen('mvp'), 'Confirm', settle=SETTLE['mvp'])
                self.left_labyrinth = True
            elif s == 'area_select':
                if self.left_labyrinth or self.entered:
                    self._finish()
                self._entry_action(SELECT_TEAM, 'area_select', img, 'Select Team')
            elif s == 'team':
                if self.left_labyrinth:
                    self._finish()
                if self.entered:            # đã vào rồi mà lại về màn xếp đội: không bấm Start lần nữa (tốn một lượt)
                    raise BotError(t('err_team_again') + t('image', path=self.save_debug(img, 'team_again')))
                self._entry_action(TEAM_START, 'team', img, 'Start')
                self.entered, self.entry_check = True, True
                team_loading_until = time.monotonic() + TEAM_ENTRY_TIMEOUT
                self.log(t('log_wait_entry'))
            elif conn_since:
                if time.time() - conn_since > CONNECTION_WAIT:
                    raise BotError(t('err_connection', secs=f'{CONNECTION_WAIT:.0f}')
                                   + t('image', path=self.save_debug(img, 'connection')))
            else:
                if tutorial_at is not None and time.time() - tutorial_at > TUTORIAL_CONFIRM_WAIT:
                    # popup xác nhận Skip Tutorial chưa có ảnh calib: màn lạ sau cú bấm = dừng, không bấm gì
                    raise BotError(t('err_unknown_popup') + t('image', path=self.save_debug(img, 'unknown_popup')))
                if time.time() - still_since > STATIC_LIMIT:
                    raise BotError(t('err_static', secs=f'{STATIC_LIMIT:.0f}')
                                   + t('image', path=self.save_debug(img, 'unknown_screen')))
                if not in_battle and time.time() - known_at > UNKNOWN_LIMIT:
                    raise BotError(t('err_unknown_screen', secs=f'{UNKNOWN_LIMIT:.0f}')
                                   + t('image', path=self.save_debug(img, 'unknown_screen')))
            self._stop.wait(BATTLE_SLEEP if s == 'battle' else LOOP_SLEEP)

    def _run(self):
        keep_awake(True)
        self.started = datetime.now()
        failed = False
        try:
            prepare_emulator(self.win, self.cfg.auto_restore, self.log, t, restore_emulator, 'log_restored')
            self._loop()
        except Finished as e:
            self.outcome, self.result = e.outcome, str(e)
            self.log(self.result, {'done': 'done', 'stopped': 'warn'}.get(e.outcome, 'error'))
        except StopRequested:
            self.outcome, self.result = 'stopped', t('stopped')
            self.log(self.result, 'warn')
        except BotError as e:
            self.outcome, self.result = 'failed', str(e)
            self.log(self.result, 'error')
            failed = True
        except Exception as e:
            self.outcome, self.result = 'failed', t('err_unexpected', err=repr(e))
            self.log(self.result, 'error')
            failed = True
        finally:
            try:
                self.win.release()
            except (OSError, pywintypes.error, BotError):
                pass  # The game may already have closed; still complete cleanup.
            if failed:
                folder = self.dump_recent()
                if folder:
                    self.log(t('log_diag_saved', n=len(self._recent), folder=folder))
            keep_awake(False)
            self.write_history()
            self.on_update(self)

    def write_history(self):
        row = {'started': f'{self.started:%Y-%m-%d %H:%M:%S}',
               'minutes': f'{self.elapsed() / 60:.1f}',
               'battles': self.battles, 'morale': '' if self.morale is None else self.morale,
               'outcome': self.outcome or '', 'result': self.result or ''}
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
    try:
        with open(HISTORY, encoding='utf-8', newline='') as f:
            rows = list(csv.DictReader(f))
    except OSError:
        return []
    rows.reverse()
    return rows[:limit] if limit else rows


# ================================================================== Ghi hình (chỉ chụp, không bấm)
class Recorder:
    """Chụp màn hình game trong lúc người dùng tự chơi (khung hình khi màn hình đổi + ngay trước mỗi cú bấm chuột trái,
    kèm tọa độ trong clicks.csv), để lấy ảnh mẫu cho màn chưa biết. Không gửi thao tác nào vào game."""

    EVERY = 0.2
    CHANGE = 6.0
    MIN_GAP = 1.0
    MAX_MINUTES = 30
    STOP_FLAG = os.path.join(LOGS, 'stop_record.flag')

    def __init__(self, window: GameWindow, on_log=None):
        self.win = window
        self.on_log = on_log or (lambda msg, level: print(msg))
        self._stop = threading.Event()
        self.thread = None
        self.folder = os.path.join(CAPTURES, f'record_{datetime.now():%Y%m%d_%H%M%S}')
        self.saved = 0

    def stop(self):
        self._stop.set()

    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _small(self, img):
        return cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (240, 135), interpolation=cv2.INTER_AREA).astype(
            np.int16)

    def _save(self, img, tag):
        self.saved += 1
        name = f'{self.saved:04d}_{datetime.now():%H%M%S}_{tag}.png'
        imwrite(os.path.join(self.folder, name), img)
        return name

    def _run(self):
        os.makedirs(self.folder, exist_ok=True)
        if os.path.exists(self.STOP_FLAG):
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
                down = bool(win32api.GetAsyncKeyState(0x01) & 0x8000)
                if down and not was_down and last is not None:
                    pos = self.win.cursor_on_game()
                    base = self.win.to_base(*pos) if pos else None
                    if base:
                        name = self._save(last, f'click_{base[0]}_{base[1]}')
                        w.writerow([f'{time.time() - started:.2f}', base[0], base[1], name])
                        f.flush()
                was_down = down
                if time.time() < next_capture:
                    time.sleep(0.01)
                    continue
                next_capture = time.time() + self.EVERY
                img = self.win.capture()
                if img is not None:
                    small = self._small(img)
                    if last_small is None or (np.abs(small - last_small).mean() > self.CHANGE
                                               and time.time() - last_saved_at > self.MIN_GAP):
                        self._save(img, 'screen')
                        last_small, last_saved_at = small, time.time()
                    last = img
        self.on_log(t('rec_end', n=self.saved, folder=self.folder), 'info')

if __name__ == '__main__':
    if '--record' in sys.argv:
        os.makedirs(LOGS, exist_ok=True)
        gw = GameWindow()
        if not gw.find():
            sys.exit(t('err_no_window'))
        rec = Recorder(gw, on_log=lambda m, _l: print(m, flush=True))
        rec._run()
