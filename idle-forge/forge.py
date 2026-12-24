"""Idle Forge - engine tự chơi sự kiện "Artena's Idle Forge" của Epic Seven bản Steam (PC client).

- Chụp màn hình ngầm bằng PrintWindow, click ngầm bằng PostMessage (shared/steam_window.py, giống Auto Repeat Battle).
- Mọi tọa độ tính trên khung chuẩn BASE_W x BASE_H (shared/base_frame.py) rồi quy đổi theo kích thước cửa sổ hiện tại.
- Việc làm (theo thứ tự ưu tiên; mỗi việc có công tắc trong Settings, mặc định bật):
    bán đồ khi kho đầy (huy hiệu "Full") hoặc số đồ đạt ngưỡng sell_at (dòng "N/cap" trên ô kho) -> mở kho -> Sell All,
    bấm vòng FEVER khi đủ 100% và Artena còn thể lực, nhận thưởng Mission khi thẻ sáng viền,
    nhận thưởng Request (tab Daily Delivery) khi nút Request có chấm cam: mở popup, bấm vào thẻ đã xong (chấm cam)
    trái nhất (game nhận hết các thẻ đã xong cùng lúc), đóng popup. Không bao giờ bấm tab Special Delivery. Thẻ đã nhận
    có dấu "Complete" xanh và bị dời về cuối danh sách: chỉ khi thẻ trái nhất cũng "Complete" (mọi thẻ trong ngày đã
    nhận) mới nhớ ngày (request_day) và không mở lại tới giờ reset của máy chủ; chưa thì nút có chấm lại là nhận tiếp
    (mở mà không có gì để nhận trong khi chấm trên nút vẫn còn: chờ lâu dần 5 / 10 / 20 / 30 phút). Banner phần thưởng
    của game đè lên hai tab sau khi nhận: vẫn là popup Request (dòng chân popup), không bấm gì tới khi thấy lại tab,
    nâng cấp thẻ có mũi tên cam tới khi hết,
    bấm Challenge khi đủ 4/4 điều kiện, đã mua hết nâng cấp và nút sáng (từ lúc bấm tới khi có kết quả không bấm gì,
    kể cả FEVER). Thắng -> Confirm. Thua (Đại ca chọn 17/12) -> Back, mở bảng Upgrade xem còn thẻ có giá không (kể cả
    khi nút Upgrade không có mũi tên): còn thì chờ đủ tiền mua nốt rồi mới đánh lại; mọi thẻ đã "Complete" / "Unlocks at
    Lv. N" thì lần thua sau bấm Retry (và Confirm nếu game hỏi lại) tới khi thắng. Lần thua đầu sau một trận thắng luôn
    bấm Back. Thua LOSS_STREAK_MAX lần liên tiếp: bấm Back rồi dừng báo lỗi.
- Nguyên tắc an toàn (AGENTS.md mục 2): chỉ bấm khi nhận ra đúng màn hình; gặp cảnh báo của game hay bấm mà kết quả
  khác dự kiến thì dừng ngay (lưu ảnh vào logs/). Màn Rèn bị popup lạ / banner thưởng che: chờ COVERED_WAIT giây, không
  bấm (popup lạ có dòng "Tap to close." sáng đủ CLOSE_WORDS giây thì đóng bằng dòng đó); màn lạ: chờ UNKNOWN_WAIT giây (đứng yên: STILL_WAIT); chưa hết mới dừng.
- Mất kết nối: chạm vào thông báo của game ngay rồi mỗi ANSWER_WAIT giây, tối đa CONNECTION_WAIT giây; game kết nối lại
  thì vòng chính làm tiếp việc đang dở.
- Bấm tới khi được: cú bấm không có tác dụng sau ANSWER_WAIT giây (chỉ tính lúc nút còn hiện, không bị
  che) thì chụp ảnh mới và chỉ bấm lại khi ảnh đó vẫn qua đúng phép kiểm của cú bấm đầu (cùng màn, nút vẫn sẵn sàng, chưa
  có gì cú bấm đầu làm đổi đã đổi); thấy gì khác thì không bấm, để vòng chính / phần xử lý sẵn có lo. Mỗi bước tối đa TAPS
  cú bấm (kể cả cú đầu), sau cú cuối vẫn chờ đủ ANSWER_WAIT giây rồi mới dừng báo lỗi. Sell All và nút giá: chỉ bấm lại
  khi kho / thẻ còn y nguyên, chưa bấm Dừng, chưa hết giờ; một lần bán / mua chỉ tính một lần. Ảnh ngay trước cú bấm đầu
  sai phép kiểm thì nhìn thêm tối đa LOOK_AGAIN giây rồi để vòng chính xử lý màn đang thấy. Vùng cấm được kiểm trước mọi
  cú bấm, kể cả cú bấm lại.
  Có danh sách vùng cấm bấm (FORBIDDEN_ZONES: Exchange, nút quay lại, "?", Retry trừ bước bấm Retry khi thua mà đã mua hết nâng cấp, thẻ Mission trừ bước nhận thưởng, nút Request trừ bước mở popup để nhận thưởng...) kiểm trong send_tap().
"""
from __future__ import annotations

import collections
import csv
import ctypes
import itertools
import json
import math
import os
import random
import sys
import threading
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

import cv2
import numpy as np

from i18n import t
import steam_window
from adb_game import restore_emulator
from bot_base import DiagBuffer, VisionMixin, prepare_emulator
from checklist import SERVERS, period
from usage_stats import RETRY_COOLDOWN as ACTIVITY_RETRY
from steam_window import BASE_H, BASE_W, CONNECTION_TAP, imread, imwrite, keep_awake  # noqa: F401

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get('ARKYSUITE_DATA') or ROOT
ASSETS = os.path.join(ROOT, 'assets')
LOGS = os.path.join(DATA, 'logs')
SETTINGS = os.path.join(DATA, 'settings.json')
HISTORY = os.path.join(LOGS, 'history.csv')
DIAG = os.path.join(LOGS, 'diag')

TITLE_REGION = (24, 0, 234, 50)
CRAFTING_LABEL_REGION = (213, 452, 333, 498)
UPGRADE_HEADER_REGION = (397, 193, 557, 239)
TAP_CLOSE_REGION = (377, 492, 587, BASE_H)
STORAGE_TITLE_REGION = (417, 54, 542, 100)
SELL_ALL_REGION = (417, 442, 547, 493)
LEVELUP_TITLE_REGION = (377, 89, 587, 145)
CRAFTING_TITLE_REGION = (412, 104, 552, 145)
REQUEST_TAB_REGION = (298, 67, 468, 110)
REQUEST_FOOTER_REGION = (277, 408, 545, 467)
CHALLENGE_TITLE_REGION = (387, 104, 577, 145)
CHALLENGE_BTN_BAND = (398, 450, 562, 465)
CHALLENGE_BTN_TEXT = (437, 463, 523, 487)
FULL_BADGE_REGION = (636, 417, 766, 463)
STORAGE_COUNT_REGION = (633, 459, 729, 486)
FEVER_TEXT_REGION = (730, 475, 820, 518)
FEVER_GLOW_ROWS = (530, BASE_H)
FEVER_GLOW_X = (298, 616)
UPGRADE_BADGE_BOX = (50, 283, 81, 326)
UPGRADE_NEW_BOX = (12, 310, 38, 336)
CHALLENGE_DOTS = ((452, 114), (470, 114), (489, 114), (507, 114))
RETRY_REGION = (39, 442, 145, BASE_H)
RESULT_TITLE_REGION = (536, 114, 766, 199)
RESULT_BUTTONS_REGION = (377, 358, 587, 428)
RETRY_ASK_REGION = (436, 214, 684, 274)
RETRY_ASK_THRESHOLD = 0.80
CHALLENGE_INTRO_REGION = (425, 245, 530, 330)
INTRO_THRESHOLD = 0.75
REQUEST_DOT_BOX = (16, 390, 42, 414)
REQUEST_BAND = (99, 325, 863, 346)
REQUEST_DAILY_PATCH = (437, 85, 467, 94)
REQUEST_SPECIAL_PATCH = (641, 85, 666, 94)
REQUEST_TAB_WARM_GAP = 6
REQUEST_COMPLETE_REGION = (135, 253, 231, 284)
REQUEST_COMPLETE_SLOTS = (0, 159, 317, 475)
REQUEST_COMPLETE_THRESHOLD = 0.5
REQUEST_CARDS_REGION = (99, 160, 863, 415)
MISSION_CARD = (740, 55, 939, 129)
MISSION_RING = ((725, 42, 951, 141), (732, 49, 944, 135))
DOT_R = 3
PRICE_ROW_REGION = (0, 437, BASE_W, 493)
CARD_HALF_W = 80
CARD_ROWS = (273, 497)
PANEL_REGION = (0, 239, BASE_W, 507)
PRICE_COIN_THRESHOLD = 0.80
UPGRADE_LOCK_THRESHOLD = 0.80
UPGRADE_COMPLETE_THRESHOLD = 0.70
PRICE_PEAK_GAP = 60
CARD_PITCH = 168.75
CARD_ANCHOR_DX = {'coin': 0, 'lock': 2, 'complete': 75, 'arrow': 91}
CARD_SLOT_TOL = 6
CARD_PILL = (-16, 107)
MIN_FULL_SLOTS = 3
UPGRADE_PANEL_X = (0, BASE_W)
UPGRADE_PANEL_INNER_X = (18, 941)
STORAGE_PANEL = (189, 60, 775, 497)
STORAGE_COUNT_STRIP = (420, 94, 540, 122)

STORAGE_TAP = (668, 468)
SELL_ALL = (BASE_W // 2, 466)
UPGRADE_BTN = (47, 338)
UPGRADE_CLOSE = (646, 159)
CHALLENGE_LABEL = (BASE_W // 2, 98)
CHALLENGE_BTN = (BASE_W // 2, 474)
BACK_BTN = (437, 390)
RETRY_BTN = (526, 390)
RETRY_CONFIRM_BTN = (560, 345)
CONFIRM_BTN = (BASE_W // 2, 388)
MISSION_TAP = (838, 91)
REQUEST_TAP = (54, 418)
REQUEST_CARD_DX, REQUEST_CARD_Y, REQUEST_CARD_MAX_X = 22, 227, 839
FEVER_TAP = (773, 483)
PRICE_TAP_DX, PRICE_TAP_Y = -8, 470
SPREAD = {'storage': (25, 5), 'sell_all': (40, 8), 'upgrade_btn': (8, 8), 'close_upgrade': (10, 8),
          'challenge_label': (25, 5), 'challenge_btn': (35, 6), 'fever': (8, 8), 'price': (6, 4),
          'tap_close': (20, 3), 'back_btn': (10, 8), 'confirm_btn': (12, 6), 'mission': (30, 10),
          'request_btn': (8, 8), 'request_card': (20, 10), 'retry_btn': (10, 8), 'retry_confirm': (20, 6),
          'connection': (40, 10)}

FORBIDDEN_ZONES = {
    'back': (0, 0, 45, 50),
    'help': (210, 2, 257, 47),
    'mission': (730, 44, 955, 145),
    'exchange': (34, 452, 135, BASE_H),
    'request': (9, 382, 90, 460),
    'skills': (860, 223, 931, 390),
    'strike': (826, 397, BASE_W, BASE_H),
    'popup_prev': (84, 238, 145, 319),
    'popup_next': (814, 238, 880, 319),
    'retry_popup': (496, 358, 562, 428),
}
ZONE_KEYS = {'back': 'zone_back', 'help': 'zone_help', 'mission': 'zone_mission', 'exchange': 'zone_exchange',
             'request': 'zone_request', 'skills': 'zone_skills', 'strike': 'zone_strike',
             'popup_prev': 'zone_popup_prev', 'popup_next': 'zone_popup_next', 'retry_popup': 'zone_retry_popup'}
UPGRADE_ZONES = ('back', 'help', 'mission')

SCREEN_THRESHOLD = 0.75
TITLE_THRESHOLD = 0.65
COVERED_BRIGHT = 0.7
ARROW_THRESHOLD = 0.65
ARROW_LOOK = 0.8
ARROW_ORANGE = 0.06
ARROW_GREEN = 120
FEVER_THRESHOLD = 0.88
RETRY_THRESHOLD = 0.85
FULL_THRESHOLD = 0.80
DIGIT_CHARS = '0123456789/'
DIGIT_W, DIGIT_ROWS = 11, (3, 23)
DIGIT_INK = 115
DIGIT_MAX_W = 12
DIGIT_MIN = 0.85
DIGIT_MARGIN = 0.08
BADGE_MIN_PIXELS = 25
GLOW_ORANGE = 0.20
MISSION_GLOW = 0.17
REQUEST_DOT_MIN = 15
REQUEST_DOT_WHITE = 5
REQUEST_CARD_DOT_MIN = 20
REQUEST_DOT_TOL = 6
MISSION_CHANGED = 18.0
BTN_LIT_MEAN, BTN_LIT_SAT, BTN_LIT_WHITE = 140, 45, 60
BTN_OFF_MEAN, BTN_OFF_SAT = 175, 30

TAPS = 3
ANSWER_WAIT = 5.0
COVERED_WAIT = 15.0
STILL_WAIT = 30.0
UNKNOWN_WAIT = 60.0
CONNECTION_WAIT = 60.0
LOSS_REST = 1.0
POPUP_AWAY = 1.0
CLOSE_WORDS = 1.0
SETTLE_DEFAULT = 0.15
STAMINA_REGION = (219, 323, 308, 413)
STAMINA_MIN = 150
STAMINA_MAX = 850
TIRED_RECHECK = 0.5
FEVER_TIRED_MISSES = 3
FEVER_SETTLE = 1.0
POPUP_SETTLE = 0.5
LOOK_AGAIN = 2.0
PANEL_STILL = 3.0
PANEL_HOLD = 0.6
PANEL_MAX_WAIT = 5.0
CARD_CHANGED = 6.0
CARD_STRIPS = ((-109, 455, -12, 487), (-109, 418, -14, 448), (-42, 306, -8, 330))
STRIP_CHANGED = 1.5
MAX_UPGRADE_TAPS = 100
UPGRADE_MOVED_RETRIES = 3
CHALLENGE_WAIT = 30.0
CHALLENGE_RUN_MAX = 40.0
CHALLENGE_RETRY = 60.0
LOSS_STREAK_MAX = 10
UNSURE_FIGHT_AFTER = 2
MISSION_LOOK = 0.3
MISSION_PULSE = 2.0
MISSION_SETTLE = 3.3
REQUEST_CONFIRM = 0.5
REQUEST_COOLDOWN = 300.0
REQUEST_COOLDOWN_MAX = 1800.0
DEFAULT_SERVER = 'Global'
UPGRADE_COOLDOWN = 120.0
CHALLENGE_COOLDOWN = 300.0
LOOP_SLEEP = 0.3
CHALLENGE_SLEEP = 0.8
MIN_CONTENT_W = 720
POINTER_STILL = 1.0
POINTER_TIMEOUT = 10.0
TAP_DELAY = (0.10, 0.20)
TAP_JITTER = 0.15
TAP_HOLD = (0.10, 0.20)
RECENT_FRAMES, RECENT_EVERY = 30, 0.5
DIAG_KEEP_RUNS = 5
HISTORY_FIELDS = ['started', 'minutes', 'sold', 'upgrades', 'fevers', 'challenges', 'outcome', 'result', 'missions',
                  'requests']

POPUPS = ('storage', 'levelup', 'crafting', 'request', 'challenge')
RESULTS = ('challenge_failed', 'challenge_success')
RUNNING = ('challenge_intro', 'challenge_run')
TOOK, IGNORED, COVERED = 'took', 'ignored', 'covered'
GAVE_UP, LEFT, LOST, NOT_TAPPED = 'gave up', 'left', 'lost', 'not tapped'
SCREEN_KEYS = {'main': 'scr_main', 'upgrade': 'scr_upgrade', 'storage': 'scr_storage', 'levelup': 'scr_levelup',
               'crafting': 'scr_crafting', 'request': 'scr_request', 'challenge': 'scr_challenge',
               'covered': 'scr_covered', 'connection': 'scr_connection', 'challenge_run': 'scr_challenge_run',
               'challenge_intro': 'scr_challenge_run',
               'challenge_failed': 'scr_challenge_failed', 'challenge_success': 'scr_challenge_success'}


def screen_text(state):
    return t(SCREEN_KEYS.get(state, 'scr_unknown'))

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass


class BotError(Exception):
    """Lỗi khiến bot phải dừng (popup lạ, bấm mà kết quả khác dự kiến...)."""


class StopRequested(Exception):
    """Người dùng bấm Dừng (không phải lỗi)."""


class Finished(Exception):
    """Dừng bình thường (hết giới hạn thời gian)."""


class ConnectionLost(Exception):
    pass


class GameWindow(steam_window.GameWindow):
    """Cửa sổ game bản Steam (shared/steam_window.py); lỗi báo bằng BotError theo ngôn ngữ của tool."""
    NO_RECT_ERROR = 'err_no_rect'

    def error(self, key):
        return BotError(t(key))


def forbidden_zone(point, screen=None, allow=()):
    """Tên vùng cấm chứa `point` (trên màn `screen`), hoặc None nếu được bấm. `allow`: vùng cú bấm này được phép bấm."""
    x, y = point
    names = UPGRADE_ZONES if screen == 'upgrade' else FORBIDDEN_ZONES
    for name in names:
        if name in allow:
            continue
        x0, y0, x1, y1 = FORBIDDEN_ZONES[name]
        if x0 <= x < x1 and y0 <= y < y1:
            return name
    return None


def _request_orange(img):
    """Mặt nạ điểm cam của chấm Request (đậm hơn mũi tên nâng cấp: xanh lá thấp hơn)."""
    b, g, r = (img[..., i].astype(np.int16) for i in range(3))
    return (r > 190) & (g > 60) & (g < 130) & (b < 90) & (r - g > 80)


def _orange(img):
    """Mặt nạ điểm cam (mũi tên nâng cấp, lửa Fever): đỏ cao, xanh dương thấp, xanh lá vừa."""
    b, g, r = (img[..., i].astype(np.int16) for i in range(3))
    return (r > 190) & (r - b > 90) & (g > 70) & (g < 200) & (r - g > 40)


def digit_ink(img, x_off=0):
    """Độ đậm (float32) của STORAGE_COUNT_REGION; x_off: độ dời ngang của nhóm giữa trên khung rộng hơn BASE_W."""
    x0, y0, x1, y1 = STORAGE_COUNT_REGION
    return 255.0 - img[y0:y1, x0 + x_off:x1 + x_off, 1].astype(np.float32)


def digit_spans(ink):
    """Các đoạn cột [a, b) có điểm đậm > DIGIT_INK, từ trái sang phải."""
    cols = (ink > DIGIT_INK).any(axis=0)
    spans, x = [], 0
    while x < len(cols):
        if cols[x]:
            a = x
            while x < len(cols) and cols[x]:
                x += 1
            spans.append((a, x))
        else:
            x += 1
    return spans


def digit_window(ink, a, b, dx=0, dy=0):
    """Cửa sổ DIGIT_W x (DIGIT_ROWS) canh giữa đoạn [a, b), dời (dx, dy); None nếu ra ngoài vùng."""
    x = (a + b) // 2 + dx - DIGIT_W // 2
    y0, y1 = DIGIT_ROWS[0] + dy, DIGIT_ROWS[1] + dy
    if x < 0 or x + DIGIT_W > ink.shape[1] or y0 < 0 or y1 > ink.shape[0]:
        return None
    return ink[y0:y1, x:x + DIGIT_W]


def _digit_blur(w):
    return cv2.GaussianBlur(w, (3, 3), 0.8)


def _ncc(a, b):
    """NCC của hai ô chữ số; Android android/tools/export_forge.py dùng để xuất số mẫu cho test so khớp (DigitNcc)."""
    a = a - a.mean()
    b = b - b.mean()
    n = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum()) / n if n > 0 else 0.0


_DIGIT_BANK_CACHE = collections.OrderedDict()


def _digit_bank(samples):
    """Ma trận mẫu chữ số đã chuẩn hoá (zero-mean, L2-unit-norm): tính một lần cho mỗi bộ mẫu (LRU tối đa 4)."""
    key = (id(samples), len(samples), sum(len(v) for v in samples.values()))
    cached = _DIGIT_BANK_CACHE.get(key)
    if cached is not None and cached[0] is samples:
        _DIGIT_BANK_CACHE.move_to_end(key)
        return cached[1], cached[2]
    rows, slices, idx = [], [], 0
    for ch, ss in samples.items():
        start = idx
        for s in ss:
            v = s.reshape(-1).astype(np.float32)
            v = v - v.mean()
            norm = float(np.sqrt((v * v).sum()))
            rows.append(v / norm if norm > 0 else np.zeros_like(v))
            idx += 1
        slices.append((ch, start, idx))
    mat = np.stack(rows) if rows else np.zeros((0, 0), np.float32)
    _DIGIT_BANK_CACHE[key] = (samples, mat, slices)
    if len(_DIGIT_BANK_CACHE) > 4:
        _DIGIT_BANK_CACHE.popitem(last=False)
    return mat, slices


def load_digit_samples(path=None):
    """{ký tự: [mẫu đã làm mờ]} từ assets/storage_digits.png: hàng i là ký tự DIGIT_CHARS[i], mỗi ô DIGIT_W x cao
    cửa sổ là một mẫu độ đậm (ô toàn 0 = trống)."""
    img = imread(path or os.path.join(ASSETS, 'storage_digits.png'))
    if img is None:
        raise FileNotFoundError(t('err_assets_missing', name='storage_digits'))
    gray = img[..., 1].astype(np.float32) if img.ndim == 3 else img.astype(np.float32)
    h = DIGIT_ROWS[1] - DIGIT_ROWS[0]
    out = {}
    for i, ch in enumerate(DIGIT_CHARS):
        for j in range(gray.shape[1] // DIGIT_W):
            cell = gray[i * h:(i + 1) * h, j * DIGIT_W:(j + 1) * DIGIT_W]
            if cell.max() > 0:
                out.setdefault(ch, []).append(_digit_blur(cell))
    return out


def read_storage_count(img, samples, x_off=0):
    """(số đồ, sức chứa) hoặc None. Không đọc khi: ký tự quá rộng (dính / bị che), ký tự nào khớp dưới DIGIT_MIN
    hoặc không hơn ký tự thứ hai DIGIT_MARGIN, không đúng một dấu '/', thiếu số ở một bên, hoặc số đồ > sức chứa."""
    ink = digit_ink(img, x_off)
    bank, slices = _digit_bank(samples)
    text = ''
    for a, b in digit_spans(ink):
        if b - a > DIGIT_MAX_W:
            return None
        wins = [_digit_blur(w) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                if (w := digit_window(ink, a, b, dx, dy)) is not None]
        if not wins:
            return None
        w_vecs = []
        for w in wins:
            v = w.reshape(-1).astype(np.float32)
            v = v - v.mean()
            norm = float(np.sqrt((v * v).sum()))
            w_vecs.append(v / norm if norm > 0 else np.zeros_like(v))
        sim = np.stack(w_vecs) @ bank.T
        col_max = sim.max(axis=0)
        scores = sorted(((float(col_max[start:end].max()), ch) for ch, start, end in slices if end > start),
                        reverse=True)
        if scores[0][0] < DIGIT_MIN or scores[0][0] - scores[1][0] < DIGIT_MARGIN:
            return None
        text += scores[0][1]
    if text.count('/') != 1:
        return None
    n, cap = text.split('/')
    if not n or not cap or int(n) > int(cap):
        return None
    return int(n), int(cap)


def _make_mission_mask():
    (ox0, oy0, ox1, oy1), (ix0, iy0, ix1, iy1) = MISSION_RING
    mask = np.ones((oy1 - oy0, ox1 - ox0), bool)
    mask[iy0 - oy0:iy1 - oy0, ix0 - ox0:ix1 - ox0] = False
    return mask


_MISSION_MASK = _make_mission_mask()


class Vision(VisionMixin):
    SCREEN_THRESHOLD = SCREEN_THRESHOLD
    COVERED_BRIGHT = COVERED_BRIGHT
    NAMES = ('title', 'crafting_label', 'upgrade_header', 'tap_close', 'storage_title', 'sell_all', 'levelup_title',
             'crafting_title', 'request_tab', 'challenge_title', 'full_badge', 'fever_100', 'price_arrow',
             'retry_button', 'failed_title', 'success_title', 'request_complete', 'challenge_intro', 'request_footer',
             'price_coin', 'upgrade_lock', 'upgrade_complete', 'retry_ask')
    _POPUPS = (('challenge_failed', 'failed_title', RESULT_TITLE_REGION),
               ('challenge_success', 'success_title', RESULT_TITLE_REGION),
               ('storage', 'storage_title', STORAGE_TITLE_REGION),
               ('challenge', 'challenge_title', CHALLENGE_TITLE_REGION),
               ('crafting', 'crafting_title', CRAFTING_TITLE_REGION),
               ('request', 'request_tab', REQUEST_TAB_REGION),
               ('request', 'request_footer', REQUEST_FOOTER_REGION),
               ('levelup', 'levelup_title', LEVELUP_TITLE_REGION))
    _POPUP_NAMES = {name for name, _, _ in _POPUPS}

    def __init__(self):
        self.t = {}
        for name in self.NAMES:
            img = imread(os.path.join(ASSETS, f'{name}.png'))
            if img is None:
                raise FileNotFoundError(t('err_assets_missing', name=name))
            self.t[name] = img
        self._tmean = {k: max(1.0, float(v.mean())) for k, v in self.t.items()}
        self.digits = load_digit_samples()

    is_connection_error = staticmethod(steam_window.connection_error)

    def forge_state(self, img):
        """'bright': mốc màn Rèn (chữ tiêu đề) sáng; 'covered': có mà bị phủ tối (popup); None: không thấy."""
        score, bright = self._mark(img, 'title', TITLE_REGION)
        if score < TITLE_THRESHOLD:
            return None
        return 'bright' if bright > COVERED_BRIGHT else 'covered'

    def tap_close_point(self, img):
        """Tâm dòng "Tap to close." nếu đang hiện và sáng, ngược lại None. TM_CCOEFF_NORMED không phân biệt sáng tối:
        popup đã biết mà bị một hộp thoại lạ phủ tối lên trên vẫn khớp, nên phải kiểm cả độ sáng (đo 11/12: popup thật
        1.00-1.46 lần mẫu; phủ tối 0.34-0.50)."""
        score, bright, (x, y, tw, th) = self._locate(img, 'tap_close', TAP_CLOSE_REGION)
        if score < SCREEN_THRESHOLD or bright <= COVERED_BRIGHT:
            return None
        return x + tw // 2, y + th // 2

    def diagnose(self, img):
        """Top 5 điểm so khớp mẫu trên `img` cho dòng [diag] khi dừng vì lỗi."""
        checks = (('title', TITLE_REGION),
                  ('crafting_label', CRAFTING_LABEL_REGION),
                  ('upgrade_header', UPGRADE_HEADER_REGION),
                  ('tap_close', TAP_CLOSE_REGION),
                  ('storage_title', STORAGE_TITLE_REGION),
                  ('challenge_title', CHALLENGE_TITLE_REGION),
                  ('request_tab', REQUEST_TAB_REGION),
                  ('levelup_title', LEVELUP_TITLE_REGION))
        scored = sorted(((self.best(img, self.t[k], reg)[0], k) for k, reg in checks), reverse=True)
        return ' '.join(f'{k}={s:.2f}' for s, k in scored[:5])

    def popup(self, img):
        """Popup đã biết đang mở (dòng "Tap to close." và tiêu đề đều sáng), hoặc None (kể cả khi popup đã biết bị một
        hộp thoại lạ phủ tối: khi đó screen() trả 'covered' và bot chờ, không chạm). Popup Request: tab "Daily Delivery"
        hoặc dòng chân popup sáng (banner phần thưởng che tab vẫn là popup Request; chỉ bấm khi request_tab() đúng)."""
        if self.tap_close_point(img) is None:
            return None
        for name, tmpl, region in self._POPUPS:
            if self._bright_match(img, tmpl, region):
                return name
        return None

    def request_tab(self, img):
        """Tab "Daily Delivery" của popup Request hiện và sáng: không có banner phần thưởng đè lên. Chỉ khi đó mới đọc
        chấm / dấu "Complete" (banner che cả nền hai tab) và mới bấm vào popup."""
        return self._bright_match(img, 'request_tab', REQUEST_TAB_REGION)

    def screen(self, img):
        """'connection', một trong POPUPS / RESULTS, 'upgrade' (bảng Upgrade mở), 'main' (màn Rèn không bị che),
        'challenge_intro' (màn mở đầu Challenge: cái đe hồng giữa màn), 'challenge_run' (đang đánh Challenge: không có
        nhãn Crafting Info, có nút Retry góc dưới trái), 'covered' (màn Rèn bị phủ tối bởi popup lạ / đang mở), hoặc None
        (màn lạ / chuyển cảnh / đếm ngược Challenge)."""
        if self.is_connection_error(img):
            return 'connection'
        pop = self.popup(img)
        if pop:
            return pop
        if self.challenge_intro(img):
            return 'challenge_intro'
        state = self.forge_state(img)
        if state == 'bright':
            if self._bright_match(img, 'upgrade_header', UPGRADE_HEADER_REGION):
                return 'upgrade'
            if self._bright_match(img, 'crafting_label', CRAFTING_LABEL_REGION):
                return 'main'
            if self.best(img, self.t['retry_button'], RETRY_REGION)[0] >= RETRY_THRESHOLD:
                return 'challenge_run'
            return None
        return state

    def is_screen(self, img, state):
        if state == 'connection':
            return self.is_connection_error(img)
        if state in self._POPUP_NAMES:
            if self.tap_close_point(img) is None:
                return False
            matched = None
            for name, tmpl, region in self._POPUPS:
                if self._bright_match(img, tmpl, region):
                    matched = name
                    break
            return matched == state and not self.is_connection_error(img)
        if state == 'challenge_intro':
            return self.challenge_intro(img) and not self.is_connection_error(img) and self.popup(img) is None
        if state in ('upgrade', 'main', 'challenge_run', 'covered'):
            fs = self.forge_state(img)
            if state == 'covered':
                ok = fs == 'covered'
            elif fs != 'bright':
                ok = False
            elif state == 'upgrade':
                ok = self._bright_match(img, 'upgrade_header', UPGRADE_HEADER_REGION)
            elif state == 'main':
                ok = (not self._bright_match(img, 'upgrade_header', UPGRADE_HEADER_REGION)
                      and self._bright_match(img, 'crafting_label', CRAFTING_LABEL_REGION))
            else:
                ok = (not self._bright_match(img, 'upgrade_header', UPGRADE_HEADER_REGION)
                      and not self._bright_match(img, 'crafting_label', CRAFTING_LABEL_REGION)
                      and self.best(img, self.t['retry_button'], RETRY_REGION)[0] >= RETRY_THRESHOLD)
            return ok and not self.is_connection_error(img) and not self.popup(img) and not self.challenge_intro(img)
        return self.screen(img) == state

    def challenge_intro(self, img):
        """Màn mở đầu Challenge: cái đe hồng giữa màn (đếm ngược 3-2-1 xen giữa thì không thấy đe: None)."""
        score, bright = self._mark(img, 'challenge_intro', CHALLENGE_INTRO_REGION)
        return score >= INTRO_THRESHOLD and bright > COVERED_BRIGHT

    def storage_full(self, img):
        return self.best(img, self.t['full_badge'], FULL_BADGE_REGION)[0] >= FULL_THRESHOLD

    def storage_count(self, img):
        """(số đồ, sức chứa) đọc từ dòng "N/cap" trên ô kho, hoặc None nếu không đọc chắc chắn được."""
        return read_storage_count(img, self.digits)

    def fever_active(self, img):
        """Đang Fever: viền lửa cam dọc đáy màn hình."""
        y0, y1 = FEVER_GLOW_ROWS
        x0, x1 = FEVER_GLOW_X
        return float(_orange(img[y0:y1, x0:x1]).mean()) >= GLOW_ORANGE

    @staticmethod
    def stamina(img):
        """Số điểm xanh của vòng thể lực quanh chân dung Artena (đầy ~620, mệt 0-17)."""
        x0, y0, x1, y1 = STAMINA_REGION
        p = img[y0:y1, x0:x1].astype(np.int16)
        b, r = p[..., 0], p[..., 2]
        return int(((b - r > 60) & (b > 120)).sum())

    def artena_tired(self, img):
        """Artena mệt hoặc vòng thể lực còn dưới ~1/4: game không nhận cú bấm FEVER lúc mệt (Đại ca báo) và có lúc bỏ
        qua cả cú bấm ngay lúc vòng vừa cạn (chạy thật 11/12), nên chỉ bấm khi còn đủ thể lực."""
        return not STAMINA_MIN <= self.stamina(img) <= STAMINA_MAX

    def fever_ready(self, img):
        """Vòng FEVER hiện "100%" và chưa bật Fever (khoá / < 100% / đang Fever: False)."""
        return (self.best(img, self.t['fever_100'], FEVER_TEXT_REGION)[0] >= FEVER_THRESHOLD
                and not self.fever_active(img))

    def upgrade_badge(self, img):
        """Nút Upgrade bên trái có mũi tên cam (có thẻ mua được)."""
        x0, y0, x1, y1 = UPGRADE_BADGE_BOX
        return int(_orange(img[y0:y1, x0:x1]).sum()) >= BADGE_MIN_PIXELS

    @staticmethod
    def _has_new_badge(img, region):
        x0, y0, x1, y1 = region
        box = img[y0:y1, x0:x1]
        return (int(_request_orange(box).sum()) >= REQUEST_DOT_MIN
                and int((box.min(axis=2) > 200).sum()) >= REQUEST_DOT_WHITE)

    def upgrade_new(self, img):
        """Nút Upgrade có huy hiệu chữ N cam (lần đầu sau reset)."""
        return self._has_new_badge(img, UPGRADE_NEW_BOX)

    @staticmethod
    def dot_green(img, center):
        x, y = center
        patch = img[y - DOT_R:y + DOT_R + 1, x - DOT_R:x + DOT_R + 1].reshape(-1, 3).astype(np.int16)
        b, g, r = patch.mean(axis=0)
        return bool(g > 110 and g - r > 20 and g - b > 50)

    def challenge_dots(self, img):
        """Số chấm điều kiện Challenge đã xanh (0-4)."""
        return sum(self.dot_green(img, c) for c in CHALLENGE_DOTS)

    @staticmethod
    def mission_glow(img):
        """Tỉ lệ điểm sáng ấm (kem / vàng) trên dải ngay ngoài viền thẻ Mission."""
        (ox0, oy0, ox1, oy1), _ = MISSION_RING
        p = img[oy0:oy1, ox0:ox1][_MISSION_MASK].astype(np.int16)
        b, g, r = p[:, 0], p[:, 1], p[:, 2]
        return float(((r > 200) & (g > 170) & (r - b > 25)).mean())

    def mission_claimable(self, img):
        """Thẻ Mission đang sáng viền (X/X, nhận thưởng được)."""
        return self.mission_glow(img) >= MISSION_GLOW

    @staticmethod
    def request_dot(img):
        """Nút Request có chấm cam (có thẻ Daily Delivery đã xong để nhận), không tính huy hiệu "N" có chữ trắng."""
        x0, y0, x1, y1 = REQUEST_DOT_BOX
        box = img[y0:y1, x0:x1]
        return (int(_request_orange(box).sum()) >= REQUEST_DOT_MIN
                and int((box.min(axis=2) > 200).sum()) < REQUEST_DOT_WHITE)

    @staticmethod
    def request_new(img):
        """Nút Request có huy hiệu chữ N cam (lần đầu sau reset)."""
        return Vision._has_new_badge(img, REQUEST_DOT_BOX)

    @staticmethod
    def request_daily_tab(img):
        """Popup Request đang ở tab Daily Delivery: nền tab đó trắng trung tính, nền tab Special Delivery be."""
        def warm(region):
            x0, y0, x1, y1 = region
            patch = img[y0:y1, x0:x1].reshape(-1, 3).astype(np.int32)
            return float((patch[:, 2] - patch[:, 0]).mean()) if patch.size else 0.0
        return warm(REQUEST_SPECIAL_PATCH) - warm(REQUEST_DAILY_PATCH) >= REQUEST_TAB_WARM_GAP

    @staticmethod
    def request_claimable_dots(img):
        """Hoành độ (trái sang phải) các chấm cam trên thẻ đã xong của popup Request; rỗng khi không ở tab Daily
        Delivery (tool không bao giờ bấm tab, nên không nhận thưởng ở tab Special Delivery)."""
        return Vision.request_dots_under_banner(img) if Vision.request_daily_tab(img) else []

    @staticmethod
    def request_dots_under_banner(img):
        x0, y0, x1, y1 = REQUEST_BAND
        mask = _request_orange(img[y0:y1, x0:x1]).astype(np.uint8)
        n, _, stats, cents = cv2.connectedComponentsWithStats(mask, connectivity=8)
        return sorted(int(round(cents[i][0])) + x0 for i in range(1, n)
                      if stats[i][cv2.CC_STAT_AREA] >= REQUEST_CARD_DOT_MIN)

    def request_leftmost_complete(self, img):
        """Thẻ trái nhất của popup Request (tab Daily Delivery, danh sách chưa kéo ngang) và cả thẻ 2-4 có dấu
        "Complete" sáng: mọi thẻ trong ngày đã nhận. Bị che / phủ tối / đang trượt / không chắc: False (không khoá
        ngày)."""
        if not self.request_daily_tab(img):
            return False
        x0, y0, x1, y1 = REQUEST_COMPLETE_REGION
        for dx in REQUEST_COMPLETE_SLOTS:
            score, bright, _ = self._locate(img, 'request_complete', (x0 + dx, y0, x1 + dx, y1))
            if not (score >= REQUEST_COMPLETE_THRESHOLD and bright > COVERED_BRIGHT):
                return False
        return True

    def sell_all_ready(self, img):
        """Popup kho đang mở, nút Sell All sáng (không bị phủ)."""
        return self.popup(img) == 'storage' and self._bright_match(img, 'sell_all', SELL_ALL_REGION)

    @staticmethod
    def button_style(img):
        """(độ sáng nền, độ bão hoà nền, số điểm chữ trắng) của nút Challenge trong popup Promotion Rewards."""
        x0, y0, x1, y1 = CHALLENGE_BTN_BAND
        band = img[y0:y1, x0:x1]
        mean = float(cv2.cvtColor(band, cv2.COLOR_BGR2GRAY).mean())
        sat = float(cv2.cvtColor(band, cv2.COLOR_BGR2HSV)[..., 1].mean())
        x0, y0, x1, y1 = CHALLENGE_BTN_TEXT
        white = int((cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY) > 235).sum())
        return mean, sat, white

    def challenge_button(self, img):
        """'lit' (sáng, bấm được), 'off' (xám), None (không chắc: không bấm)."""
        mean, sat, white = self.button_style(img)
        if mean < BTN_LIT_MEAN and sat > BTN_LIT_SAT and white >= BTN_LIT_WHITE:
            return 'lit'
        if mean > BTN_OFF_MEAN and sat < BTN_OFF_SAT:
            return 'off'
        return None

    def price_arrows(self, img):
        """Tâm các mũi tên cam trên nút giá của bảng Upgrade (thẻ mua được), trái sang phải."""
        x0, y0, x1, y1 = PRICE_ROW_REGION
        tmpl = self.t['price_arrow']
        th, tw = tmpl.shape[:2]
        res = cv2.matchTemplate(img[y0:y1, x0:x1], tmpl, cv2.TM_CCOEFF_NORMED)
        points = []
        while True:
            _, mx, _, (lx, ly) = cv2.minMaxLoc(res)
            if mx < ARROW_THRESHOLD:
                break
            cx, cy = lx + x0 + tw // 2, ly + y0 + th // 2
            patch = img[ly + y0:ly + y0 + th, lx + x0:lx + x0 + tw]
            mask = _orange(patch)
            if mask.mean() > ARROW_ORANGE and int(patch[..., 1][mask].sum()) >= ARROW_GREEN * int(mask.sum()):
                points.append((cx, cy))
            res[max(0, ly - th):ly + th, max(0, lx - PRICE_PEAK_GAP):lx + PRICE_PEAK_GAP] = -1
        return sorted(points)

    def _row_hits(self, img, name, threshold):
        """Hoành độ tâm các chỗ khớp mẫu `name` >= threshold trên hàng nút giá (PRICE_ROW_REGION), cách nhau ít nhất
        PRICE_PEAK_GAP theo x (và chiều cao mẫu theo y) như price_arrows, trái sang phải."""
        x0, y0, x1, y1 = PRICE_ROW_REGION
        tmpl = self.t[name]
        th, tw = tmpl.shape[:2]
        res = cv2.matchTemplate(img[y0:y1, x0:x1], tmpl, cv2.TM_CCOEFF_NORMED)
        xs = []
        while True:
            _, mx, _, (lx, ly) = cv2.minMaxLoc(res)
            if mx < threshold:
                break
            xs.append(lx + x0 + tw // 2)
            res[max(0, ly - th):ly + th, max(0, lx - PRICE_PEAK_GAP):lx + PRICE_PEAK_GAP] = -1
        return sorted(xs)

    def upgrades_left(self, img):
        """Bảng Upgrade còn thẻ chưa mua không: True khi có thẻ có giá (đồng xu hoặc mũi tên cam, giá vàng hay đỏ);
        False khi mọi thẻ thấy trọn (ít nhất MIN_FULL_SLOTS thẻ) đều đã xong ("Upgrade Complete") hoặc chờ lên cấp
        ("Unlocks at Lv. N"); None khi không chắc (bảng đang trượt, thẻ loé sáng vừa mua, không thấy gì...).

        Chỉ tính chỗ khớp có tâm trong UPGRADE_PANEL_X. Không xu / mũi tên: mỗi ổ khoá / chữ "Complete" cho một mốc thẻ
        (tâm - CARD_ANCHOR_DX); pha lưới = mốc trái nhất + trung vị độ lệch vòng của mọi mốc theo CARD_PITCH; thẻ k ở
        pha + k * CARD_PITCH thấy trọn khi nút giá (CARD_PILL) nằm trong UPGRADE_PANEL_INNER_X, và khớp với mốc gần nhất
        trong CARD_SLOT_TOL px (không mốc nào: thẻ chưa rõ)."""
        px0, px1 = UPGRADE_PANEL_X
        coins = [x for x in self._row_hits(img, 'price_coin', PRICE_COIN_THRESHOLD) if px0 <= x < px1]
        arrows = [x for x, _ in self.price_arrows(img) if px0 <= x < px1]
        if coins or arrows:
            return True
        anchors = sorted([(x - CARD_ANCHOR_DX['lock'], 'lock')
                          for x in self._row_hits(img, 'upgrade_lock', UPGRADE_LOCK_THRESHOLD) if px0 <= x < px1]
                         + [(x - CARD_ANCHOR_DX['complete'], 'complete')
                            for x in self._row_hits(img, 'upgrade_complete', UPGRADE_COMPLETE_THRESHOLD)
                            if px0 <= x < px1])
        if not anchors:
            return None
        a0 = anchors[0][0]
        phase = a0 + float(np.median([((a - a0 + CARD_PITCH / 2) % CARD_PITCH) - CARD_PITCH / 2 for a, _ in anchors]))
        ix0, ix1 = UPGRADE_PANEL_INNER_X
        lo, hi = CARD_PILL
        k = int(np.ceil((ix0 - lo - phase) / CARD_PITCH))
        full = []
        while phase + k * CARD_PITCH + hi <= ix1:
            slot = phase + k * CARD_PITCH
            near = [(abs(a - slot), kind) for a, kind in anchors if abs(a - slot) <= CARD_SLOT_TOL]
            full.append(min(near)[1] if near else None)
            k += 1
        return False if len(full) >= MIN_FULL_SLOTS and all(full) else None

    def retry_confirm(self, img):
        """Hộp thoại hỏi lại "Promotion Challenge again?" (sau cú bấm Retry): 'lit' (sáng, bấm Confirm được), 'fading'
        (đang hiện / mờ dần: chờ) hoặc None (không có). Độ sáng = trung bình điểm ảnh chỗ khớp / của mẫu (như _locate),
        > COVERED_BRIGHT là sáng. Không dùng trong screen()."""
        score, bright, _ = self._locate(img, 'retry_ask', RETRY_ASK_REGION)
        if score < RETRY_ASK_THRESHOLD:
            return None
        return 'lit' if bright > COVERED_BRIGHT else 'fading'


@dataclass
class Settings:
    sell: bool = True
    sell_at: int = 30
    sell_at_default30: bool = True
    upgrade: bool = True
    challenge: bool = True
    fever: bool = True
    missions: bool = True
    claim_requests: bool = True
    server: str = DEFAULT_SERVER
    request_day: str = ''
    check_every: float = 5.0
    max_minutes: float = 0
    stop_hotkey: str = 'f9'
    theme: str = 'light'
    pin_game: bool = False
    tap_delay: bool = False
    tap_offset: bool = False
    auto_restore: bool = False
    source: str = ''
    adb_serial: str = ''
    emulator_choice: list = None
    sound: bool = True
    tracker: bool = True
    app_pos: list = None
    tracker_pos: list = None
    language: str = 'en'

    @classmethod
    def load(cls):
        try:
            with open(SETTINGS, encoding='utf-8') as f:
                data = json.load(f)
        except FileNotFoundError:
            return cls()
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        cfg = cls(**known)
        if 'source' not in data:
            cfg.source = 'steam'
        try:
            cfg.sell_at = 0 if isinstance(cfg.sell_at, bool) else max(0, int(cfg.sell_at or 0))
        except (TypeError, ValueError, OverflowError):
            cfg.sell_at = 0
        if data.get('sell_at_default30') is not True:
            if cfg.sell_at == 0:
                cfg.sell_at = Settings.sell_at
            cfg.sell_at_default30 = True
        if not (isinstance(cfg.server, str) and cfg.server in SERVERS):
            cfg.server = DEFAULT_SERVER
        if not isinstance(cfg.request_day, str):
            cfg.request_day = ''
        return cfg

    def save(self):
        with _SAVE_LOCK:
            os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
            with open(SETTINGS, 'w', encoding='utf-8') as f:
                json.dump(asdict(self), f, indent=2)


_SAVE_LOCK = threading.Lock()


def utc_now():
    """Giờ UTC hiện tại (bài test thay hàm này để giả đồng hồ)."""
    return datetime.now(timezone.utc)


def game_day(server, now=None):
    """(khoá "<máy chủ>|<ngày trong game>", giờ reset kế tiếp theo giờ máy dạng HH:MM) của `server` lúc `now`;
    máy chủ lạ tính như Global."""
    server = server if isinstance(server, str) and server in SERVERS else DEFAULT_SERVER
    day, reset = period(server, 'daily', now or utc_now())
    return f'{server}|{day}', reset.astimezone().strftime('%H:%M')


def small_gray(img, region=None):
    """Ảnh xám thu nhỏ một nửa (int16) của `region` để so hai khung hình."""
    if region:
        x0, y0, x1, y1 = region
        img = img[y0:y1, x0:x1]
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return cv2.resize(g, (g.shape[1] // 2, g.shape[0] // 2), interpolation=cv2.INTER_AREA).astype(np.int16)


def card_region(x):
    """Vùng thẻ có nút giá ở hoành độ x."""
    return max(0, x - CARD_HALF_W - 20), CARD_ROWS[0], min(BASE_W, x + CARD_HALF_W - 20), CARD_ROWS[1]


def mission_changed(before, img):
    """Thẻ Mission đã đổi (đã nhận thưởng: hoạt cảnh / nhiệm vụ mới) giữa ảnh `before` và `img`."""
    return float(np.abs(small_gray(img, MISSION_CARD) - small_gray(before, MISSION_CARD)).mean()) > MISSION_CHANGED


def card_changed(before, img, ax):
    """Thẻ có mũi tên ở hoành độ `ax` đã đổi giữa ảnh `before` và `img`: bị xếp lại (cả vùng thẻ đổi), hoặc vẫn ở chỗ cũ
    mà giá / chỉ số / huy hiệu "+N" đổi."""
    def diff(region):
        return float(np.abs(small_gray(img, region) - small_gray(before, region)).mean())
    if diff(card_region(ax)) > CARD_CHANGED:
        return True
    return any(diff((max(0, ax + x0), y0, min(BASE_W, ax + x1), y1)) > STRIP_CHANGED for x0, y0, x1, y1 in CARD_STRIPS)


def lasting(since, lasts, at):
    if not lasts:
        return None
    return at if since is None else since


JOB_KEYS = (('sell', 'job_sell'), ('upgrade', 'job_upgrade'), ('challenge', 'job_challenge'), ('fever', 'job_fever'),
            ('missions', 'job_missions'), ('claim_requests', 'job_requests'))


def jobs_text(cfg):
    """Các việc đang bật của `cfg` (Settings), cho log lúc bắt đầu và dòng trạng thái của app.py."""
    names = [t(key) for attr, key in JOB_KEYS if getattr(cfg, attr)]
    return ', '.join(names) if names else t('job_none')


class ForgeBot:
    def __init__(self, window: GameWindow, settings: Settings, on_log=None, on_update=None, vision=None,
                 on_activity=None, on_crash=None):
        self.win = window
        self.cfg = settings
        self.adb = getattr(window, 'via_adb', False)
        self.vision = vision or Vision()
        self.on_log = on_log or (lambda msg, level: print(msg))
        self.on_update = on_update or (lambda bot: None)
        self._on_activity = on_activity
        self._on_crash = on_crash or (lambda error: None)
        self._activity_next = 0.0
        self._stop = threading.Event()
        self._stop_now = threading.Event()
        self.thread = None
        self.sold = 0
        self.upgrades = 0
        self.fevers = 0
        self.challenges = 0
        self.challenge_fails = 0
        self.missions = 0
        self.requests = 0
        self._request_day_logged = None
        self._request_idle = 0
        self._request_idle_at = 0.0
        self.result = None
        self.outcome = None
        self.screen_name = None
        self._cursor = None
        self._cursor_moved = 0.0
        self._pause = threading.Event()
        self.paused = False
        self.paused_secs = 0.0
        self.pause_start = None
        self.waiting = False
        self._img = self._seen_img = self._seen = self._still_gray = None
        self._frame_at = self._pressed_at = 0.0
        self._covered_since = self._blind_since = self._still_since = self._dots_gone_since = None
        self._claimed_now = False
        self._interrupted = False
        self._counted_result = None
        self._popup_taps, self._popup_away = {}, None
        self._words_since, self._untitled = None, False
        self._closing, self._closing_since = None, 0.0
        self._lost_since = self._lost_tapped = self._lost_back = None
        self._lost_seen, self._lost_clear, self._noted_at = 0.0, math.inf, 0.0
        self._lost_secs = 0.0
        self._comebacks = 0
        self.started = None
        self._cool = {}
        self._grace_until = 0.0
        self._challenge_pending = 0.0
        self._challenge_unanswered, self._challenges_ignored = False, 0
        self._fight_since = None
        self._loss_streak = 0
        self._after_loss = False
        self._verdict = 'due'
        self._unsure_checks = 0
        self._verdict_logged = None
        self._retry_until = 0.0
        self._after_retry = False
        self._fever_tired_misses = 0
        self._diag_buf = DiagBuffer(RECENT_FRAMES, RECENT_EVERY)
        self._recent = self._diag_buf.recent
        self._slow_logged_at = 0.0
        os.makedirs(LOGS, exist_ok=True)
        self.run_id = f'{datetime.now():%Y%m%d_%H%M%S}'
        self.logfile = os.path.join(LOGS, f'run_{self.run_id}.log')
        self._logfile = None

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
        self._write_log(f'{datetime.now():%H:%M:%S.%f}'[:-3] + f' {msg}  [trace]\n')

    def stop(self, now=False):
        """Lần 1: làm nốt việc đang dở (lượt mua, đóng bảng / popup vừa mở) rồi dừng. Lần 2 (hoặc now=True): dừng
        ngay ở lần xem màn hình kế tiếp."""
        if now or self._stop.is_set():
            self._stop_now.set()
        if not self._stop.is_set():
            self._stop.set()
            if self.thread is not None and self.thread.is_alive() and not now:
                self.log(t('log_stop_requested'))
        self._pause.clear()

    @property
    def stopping(self):
        return self._stop.is_set()

    def check_stop(self):
        if self._stop_now.is_set():
            raise StopRequested()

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

    def time_up(self):
        return self.cfg.max_minutes > 0 and self.elapsed() >= self.cfg.max_minutes * 60

    def pause_point(self):
        """Đã bấm Tạm dừng: chờ tới khi bấm Chạy tiếp (hoặc Dừng). Trả về True nếu đã tạm dừng."""
        if not self._pause.is_set() or self.stopping:
            return False
        self.paused, self.pause_start = True, time.time()
        self.log(t('log_paused'), 'warn')
        self.on_update(self)
        try:
            while self._pause.is_set() and not self.stopping:
                self.check_stop()
                time.sleep(0.1)
        finally:
            self.paused_secs += time.time() - self.pause_start
            self.paused, self.pause_start = False, None
            self.on_update(self)
        if not self.stopping:
            self.log(t('log_resumed'))
        return True

    def _remember(self, img):
        self._diag_buf.remember(img)

    def dump_recent(self):
        return self._diag_buf.dump(os.path.join(DIAG, f'run_{self.run_id}'), DIAG, DIAG_KEEP_RUNS)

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

    def fail(self, key, tag, img=None, **kw):
        """BotError với chữ `key` và ảnh màn hình hiện tại."""
        if img is None:
            try:
                img = self.win.capture()
            except Exception:
                img = None
        return BotError(t(key, **kw) + t('image', path=self.save_debug(img, tag)))

    def wait_restored(self):
        self.waiting, self.pause_start = True, time.time()
        self.log(t('log_wait_minimized'), 'warn')
        self.on_update(self)
        try:
            while self.win.alive() and self.win.minimized():
                self.check_stop()
                time.sleep(0.2)
        finally:
            self.paused_secs += time.time() - self.pause_start
            self.waiting, self.pause_start = False, None
            self.on_update(self)
        self.log(t('log_restored'))
        self._stop_now.wait(1.0)

    def grab(self, timeout=15.0):
        deadline = time.time() + timeout
        while True:
            self.check_stop()
            if not self.win.alive():
                raise BotError(t('err_game_closed'))
            if self.win.minimized():
                if self.cfg.auto_restore:
                    if self.adb:
                        restore_emulator(self.win, lambda: self.log(t('log_auto_restored'), 'warn'))
                    else:
                        self.win.restore_no_focus()
                        self._stop_now.wait(1.0)
                        if not self.win.minimized():
                            self.log(t('log_auto_restored'), 'warn')
                if self.win.minimized():
                    self.wait_restored()
                deadline = time.time() + timeout
                continue
            self._frame_at = self.game_time()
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

    def game_time(self):
        return time.time() - self.paused_secs

    def look(self):
        self._img = self.grab()
        if self.vision.is_connection_error(self._img) and self.reconnect():
            raise ConnectionLost()
        if self.loss_open:
            self.see(self._img)
        return self._img

    def see(self, img):
        if img is not self._seen_img:
            self._seen_img, self._seen = img, self.vision.screen(img)
            self._note_close_words(img)
            self._note_waits(img)
        return self._seen

    def _note_close_words(self, img):
        v = self.vision
        shown = self._seen == 'covered' and v.tap_close_point(img) is not None and v.retry_confirm(img) is None
        self._words_since = lasting(self._words_since, shown, self._frame_at)
        self._untitled = shown and self._frame_at - self._words_since >= CLOSE_WORDS
        if self._untitled:
            self._seen = 'levelup'

    def popup_in(self, img):
        popup = self.vision.popup(img)
        return 'levelup' if popup is None and self.see(img) == 'levelup' and self._untitled else popup

    def _note_waits(self, img):
        at, unknown = self._frame_at, self._seen is None
        covered = self._seen == 'covered' or (self._seen == 'request' and not self.vision.request_tab(img))
        if not covered:
            self._lost_clear += at - self._noted_at
        self._noted_at = at
        self._note_popup(img)
        self._covered_since = lasting(self._covered_since, covered, at)
        self._blind_since = lasting(self._blind_since, covered or unknown, at)
        if not unknown:
            self._still_since = None
            return
        gray = small_gray(img, PANEL_REGION)
        if self._still_since is None or np.abs(gray - self._still_gray).mean() > PANEL_STILL:
            self._still_since, self._still_gray = at, gray

    def _note_popup(self, img):
        away = any(self.vision.retry_confirm(img) is None if popup == 'retry_confirm' else self._seen != popup
                   for popup in self._popup_taps)
        self._popup_away = lasting(self._popup_away, away, self._frame_at)
        if away and self._frame_at - self._popup_away >= POPUP_AWAY:
            self._popup_taps = {}
        if self._seen not in (None, 'covered', 'connection', self._closing):
            self._closing = None

    def forget_waits(self):
        self._covered_since = self._blind_since = self._still_since = None

    def waited_too_long(self):
        def over(since, limit):
            return since is not None and self._frame_at - since > limit
        if over(self._covered_since, COVERED_WAIT):
            return COVERED_WAIT
        if self._frame_at < self._grace_until:
            return None
        if over(self._still_since, STILL_WAIT):
            return STILL_WAIT
        return UNKNOWN_WAIT if over(self._blind_since, UNKNOWN_WAIT) else None

    def stop_waiting(self, img):
        if self.waited_too_long():
            raise self.hidden_too_long(img)

    def hidden_too_long(self, img):
        if self._covered_since is not None:
            return self.fail('err_unknown_popup', 'request_banner' if self.see(img) == 'request' else 'unknown_popup', img)
        return self.fail('err_unknown_screen', 'unknown_screen', img, secs=f'{self.waited_too_long() or UNKNOWN_WAIT:g}')

    def is_back(self, img):
        return self.see(img) not in (None, 'covered') or self.vision.retry_confirm(img) is not None

    @property
    def loss_open(self):
        return self._lost_clear < COVERED_WAIT

    def reconnect(self):
        entered = away = self.game_time()
        since, tapped = self._frame_at, None
        if self.loss_open:
            since, tapped, away = self._lost_since, self._lost_tapped, self._lost_back
        sent, message_shows = False, True
        while True:
            due = message_shows and (tapped is None or self.game_time() - tapped >= ANSWER_WAIT)
            if due:
                self.wait_pointer()
            img = self.grab()
            message_shows = self.vision.is_connection_error(img)
            if not message_shows and not sent:
                self._img = img
                return False
            if not message_shows and self.is_back(img):
                break
            self.screen_name = 'connection'
            if self.stopping:
                raise StopRequested()
            if self.time_up():
                raise self.time_is_up()
            if self._frame_at - since > CONNECTION_WAIT:
                raise self.fail('err_connection', 'connection', img)
            if due and message_shows:
                if not sent:
                    self.log(t('log_connection_lost'), 'warn')
                self.send_tap(img, CONNECTION_TAP, t('scr_connection'), 'connection', SPREAD['connection'])
                sent, tapped = True, self._pressed_at
                self._lost_since, self._lost_tapped = since, tapped
            if message_shows and tapped is not None:
                self._lost_seen = self._noted_at = self._frame_at
                self._lost_clear = 0.0
            self.nap(0.1)
        self._lost_back = self.game_time()
        self._lost_secs += self._lost_back - away
        lost_secs = self._lost_back - entered
        self._grace_until += lost_secs
        self._retry_until += lost_secs
        if self._challenge_pending:
            self._challenge_pending += lost_secs
        self._after_retry = self._challenge_unanswered = False
        self._popup_taps, self._closing = {}, None
        self._comebacks += 1
        self.log(t('log_reconnected'))
        return True

    def time_is_up(self):
        return Finished(t('done_time', mins=f'{self.cfg.max_minutes:g}'))

    def wait_pointer(self):
        """Chuột thật đang di chuyển trên cửa sổ game thì chờ nó đứng yên / rời game (tối đa POINTER_TIMEOUT giây).
        Giả lập: bấm qua ADB, chuột thật không ảnh hưởng."""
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

    def pause(self, base):
        if self.cfg.tap_delay:
            base = random.uniform(max(base, TAP_DELAY[0]), max(base, TAP_DELAY[0]) + TAP_JITTER)
        self.rest(base)

    def rest(self, secs):
        while secs > LOSS_REST and self.loss_open:
            self._stop_now.wait(LOSS_REST)
            self.look()
            secs -= LOSS_REST
        self._stop_now.wait(secs)

    def click(self, point, check, what, screen, spread=(0, 0), allow=(), skip=None):
        """Bấm `point` chỉ khi ảnh chụp ngay trước đó vẫn đúng màn hình (`check(ảnh)`); trả về ảnh đó. Sai thì nhìn thêm
        tối đa LOOK_AGAIN giây: phép kiểm đúng lại thì bấm; `skip(ảnh)` đúng hoặc hết LOOK_AGAIN thì không bấm, trả về None
        (vòng chính xử lý màn đang thấy). Điểm bấm cuối cùng (sau khi lệch ngẫu nhiên) rơi vào vùng cấm của màn `screen`
        (trừ các vùng `allow`) thì dừng, không bấm."""
        self.wait_pointer()
        img = self.look()
        deadline = self.game_time() + LOOK_AGAIN
        first = True
        while not check(img):
            if skip and skip(img):
                self.trace(f'not clicking {what}: no longer needed')
                return None
            if not first and self.game_time() >= deadline:
                self.trace(f'not clicking {what}: {self.see(img)} on screen, doing it later')
                return None
            first = False
            self._stop_now.wait(0.1)
            img = self.look()
        if not first:
            self.trace(f'{what}: screen right again after a look, clicking')
        self.forget_waits()
        self.send_tap(img, point, what, screen, spread, allow)
        return img

    def click_again(self, tries, label, point, still, what, screen, spread, took, allow=()):
        def over(im):
            return took(im) or self.stopping or self.see(im) not in (None, 'covered', screen)
        if tries < TAPS:
            if still(self._img):
                self.trace(f'{label} tap ignored, tapping again (try {tries + 1}/{TAPS})')
            return self.click(point, still, what, screen, spread, allow, skip=over)
        if still(self._img) or self.wait_for(lambda im: still(im) or over(im), LOOK_AGAIN) is not None and still(self._img):
            return self._img
        return None

    def send_tap(self, img, point, what, screen, spread, allow=()):
        bx, by = point
        if self.cfg.tap_offset:
            bx += random.uniform(-spread[0], spread[0])
            by += random.uniform(-spread[1], spread[1])
        zone = forbidden_zone((bx, by), screen, allow)
        if zone:
            raise self.fail('err_forbidden_tap', 'forbidden', img, what=what, zone=t(ZONE_KEYS[zone]))
        if self.cfg.tap_delay:
            self.win.click(bx, by, hold=random.uniform(*TAP_HOLD))
        else:
            self.win.click(bx, by)
        self._pressed_at = self.game_time()
        self.trace(f'click {what} ({bx:.0f}, {by:.0f}) on {screen}')

    def wait_answer(self, home, took, shown=None, since=None, rest=None, stoppable=False):
        rest = rest or self.nap
        self._interrupted = False
        ends = self.game_time() - self._lost_secs + UNKNOWN_WAIT
        while True:
            try:
                self.look()
                if took(self._img):
                    return TOOK
                seen = self.see(self._img)
                if seen in POPUPS and seen != home:
                    return IGNORED
                offered = shown(self._img) if shown else self._blind_since is None
                if offered:
                    self.forget_waits()
                elif self.waited_too_long():
                    return COVERED
                elif stoppable and self.stopping and seen in (None, 'covered'):
                    raise StopRequested()
                since = lasting(since, offered, self._frame_at)
                if offered and self._frame_at - max(since, self._lost_seen) > ANSWER_WAIT:
                    return IGNORED
                if self._frame_at - self._lost_secs > ends:
                    return IGNORED if self._blind_since is None else COVERED
            except ConnectionLost:
                self._interrupted, since = True, None
                continue
            rest(0.1)

    def press(self, point, check, what, screen, spread, took, tag, still=None, shown=None, allow=(), skip=None, label=None,
              tapped=None, rest=None, stuck=None, popup=None):
        def ignored(n):
            return stuck() if stuck else self.fail('err_no_effect', tag, self._img, what=what, n=n)
        if popup and popup == self._closing:
            if self.game_time() - self._closing_since >= UNKNOWN_WAIT:
                raise ignored(TAPS)
        elif popup:
            self._closing, self._closing_since = popup, self.game_time()
        tries = self._popup_taps.get(popup, 0)
        if not tries:
            pressed = self.click(point, check, what, screen, spread, allow, skip)
            if pressed is None:
                return NOT_TAPPED
            tries = 1
            if tapped:
                tapped(pressed)
        while True:
            if popup:
                self._popup_taps, self._popup_away = {popup: tries}, None
            answer = self.wait_answer(screen, took, shown, self._pressed_at, rest, stoppable=True)
            if answer == TOOK:
                return TOOK
            if answer == COVERED:
                raise self.hidden_too_long(self._img)
            if self._interrupted:
                return LOST
            if not shown and self.see(self._img) != screen:
                return LEFT
            if self.click_again(tries, label or what, point, still or check, what, screen, spread, took, allow) is None:
                return TOOK if took(self._img) else GAVE_UP
            if tries >= TAPS:
                raise ignored(tries)
            tries += 1

    def spending_is_over(self):
        return self.stopping or self.time_up()

    def spend_until_proven(self, point, what, screen, spread, proven, offered, label=None):
        since, taps, tries = self._pressed_at, 1, 1
        while True:
            answer = self.wait_answer(screen, proven, since=since)
            if answer != IGNORED or tries >= TAPS or self.spending_is_over():
                return answer, taps
            since = None
            try:
                if not offered(self._img) and not offered(self.look()):
                    return answer, taps
                self.trace(f'{label or what} tap ignored, tapping again (try {tries + 1}/{TAPS})')
                self.wait_pointer()
                fits = offered(self.look())
                tries += 1
                if fits and not self.spending_is_over():
                    self.send_tap(self._img, point, what, screen, spread)
                    since, taps = self._pressed_at, taps + 1
            except ConnectionLost:
                pass

    def nap(self, interval):
        """Nghỉ giữa hai lần chụp trong wait_for / settle. Giả lập (ADB): lần chụp vừa rồi (screencap 0.15-0.45 s) đã là
        một phần quãng chờ, chỉ nghỉ phần `interval` còn thiếu (như Secret Shop); cửa sổ Steam: nghỉ đủ `interval`."""
        if self.adb:
            interval -= getattr(self.win, 'last_capture_ms', 0.0) / 1000.0
            if interval <= 0:
                return
        self._stop_now.wait(interval)

    def wait_for(self, cond, timeout, interval=0.1):
        deadline = time.time() + timeout
        while True:
            img = self.look()
            if cond(img):
                return img
            if time.time() > deadline:
                return None
            self.nap(interval)

    def settle(self, state, region, timeout=PANEL_MAX_WAIT, key=None, hold=None, mark=None):
        """Chờ màn `state` đứng yên trong `region` liên tục `hold` giây (mặc định PANEL_HOLD; hết hiệu ứng mở / xếp lại); trả về ảnh
        cuối (vẫn là màn `state`) hoặc None nếu màn hình đã rời `state`. Có `key(ảnh)` thì giá trị đó cũng phải giữ
        nguyên (vd. vị trí các chấm: vật nhỏ dời chỗ không đủ làm đổi ảnh xám trung bình). Có `mark(ảnh)` (hoành độ một
        vật, None khi không thấy) thì lúc thấy vật chỉ cần vật đó đứng yên, ảnh quanh nó đổi cũng được."""
        deadline = time.time() + timeout
        hold = PANEL_HOLD if hold is None else hold
        ref, ref_key, ref_mark, since, img = None, None, None, time.time(), None
        while True:
            img = self.look()
            if self.see(img) != state:
                return None
            cur = small_gray(img, region)
            cur_key = key(img) if key else None
            cur_mark = mark(img) if mark else None
            if cur_mark is None or ref_mark is None:
                moved = cur_mark is not ref_mark or ref is None or np.abs(cur - ref).mean() > PANEL_STILL
            else:
                moved = abs(cur_mark - ref_mark) > REQUEST_DOT_TOL
            if moved or cur_key != ref_key:
                ref, ref_key, ref_mark, since = cur, cur_key, cur_mark, time.time()
            elif time.time() - since >= hold:
                return img
            if time.time() > deadline:
                return img
            self.nap(0.1)

    def cooling(self, job):
        return time.time() < self._cool.get(job, 0.0)

    def popup_instead(self, seen, expected, what):
        """Sau cú bấm mở `what` mà game hiện một popup "Tap to close" đã biết khác `expected` (vd. Forge Level Up tự
        hiện khi lò lên cấp, chạy thật 12/12): không phải lỗi. Trả về True để việc đang làm trả lại vòng chính (vòng
        chính đóng popup rồi chọn lại việc). Không bấm thêm gì ở đây."""
        if seen in POPUPS and seen != expected:
            self.trace(f'{seen} popup appeared instead of {what}: closing it first')
            return True
        return False

    def check_other_screen(self, expected, name, what, tag):
        seen = self.see(self._img)
        if seen == expected or self.popup_instead(seen, expected, name):
            return
        if self._blind_since is not None:
            self.trace(f'{name} is covered: waiting for it')
            return
        raise self.fail('err_unexpected', tag, self._img, what=what, seen=screen_text(seen))

    def request_open(self, img):
        """Popup Request mở và thấy tab "Daily Delivery" (không có banner phần thưởng đè lên): mới được bấm vào popup."""
        return self.vision.popup(img) == 'request' and self.vision.request_tab(img)

    def banner_over_request(self, img):
        return self.vision.popup(img) == 'request' and not self.vision.request_tab(img)

    def wait_request_tab(self, img=None):
        """Popup Request mà banner phần thưởng che tab (chỉ nhận ra nhờ dòng chân popup): chờ, không bấm gì, tới khi thấy
        lại tab. Trả về ảnh cuối: có tab, hoặc không còn là popup Request (phần gọi xem v.popup). Quá COVERED_WAIT giây
        thì dừng như popup lạ. Vừa nhận thưởng xong thì không chờ banner: trả về ngay ảnh đang bị che."""
        img = self.look() if img is None else img
        since = None
        while self.banner_over_request(img) and not self._claimed_now:
            if since is None:
                since = self.game_time()
                self.trace('reward banner over the Request tabs: waiting, tapping nothing')
            self.see(img)
            self.stop_waiting(img)
            self._stop_now.wait(0.1)
            img = self.look()
        if since is not None:
            self.trace(f'Request tabs visible again after {self.game_time() - since:.1f} s')
        return img

    def settle_request(self, region, key=None, mark=None):
        """settle() của popup Request mà ảnh trả về luôn thấy tab (banner phần thưởng che tab thì chờ banner tan rồi chờ
        đứng yên lại); `key` cũng phải giữ nguyên, `mark` như settle(). None khi popup Request đã rời đi, hoặc vừa nhận
        thưởng xong mà banner che tab."""
        v = self.vision
        deadline = self.game_time() + COVERED_WAIT + PANEL_MAX_WAIT
        while True:
            if not self.request_open(self.wait_request_tab()):
                return None
            img = self.settle('request', region, key=lambda im: (v.request_tab(im), key and key(im)), mark=mark)
            if img is None or v.request_tab(img):
                return img
            if self.game_time() > deadline:
                raise self.fail('err_unknown_popup', 'request_banner', img)

    def close_popup(self, kind):
        """Đóng popup đã biết `kind` bằng cách chạm vào dòng "Tap to close.", rồi kiểm popup đã đóng; popup vẫn y nguyên
        thì chạm lại (tối đa TAPS cú). Popup Request có banner phần thưởng che tab: chờ banner tan rồi mới chạm."""
        v = self.vision
        self.pause(POPUP_SETTLE)
        img = self.look()
        if kind == 'request':
            img = self.wait_request_tab(img)
            still = self.request_open
        else:
            still = lambda im: self.popup_in(im) == kind      # noqa: E731
        point = v.tap_close_point(img) if still(img) else None
        if point is None:
            return
        if self._untitled:
            self.save_debug(img, 'untitled_popup')
            self.trace(f'a popup without a title it knows: closing it by its Tap to close words at {point}')
        if self.press(point, still, 'Tap to close', kind, SPREAD['tap_close'], lambda im: self.popup_in(im) != kind,
                      'popup_stuck',
                      stuck=lambda: self.fail('err_popup_stuck', 'popup_stuck', what=screen_text(kind)), popup=kind) == TOOK:
            self.log(t('log_popup_closed', what=screen_text(kind)))

    def sell_due(self, img):
        """Lý do bán kho trên ảnh màn Rèn `img`: ('full', None) khi có huy hiệu "Full", ('at', (số đồ, sức chứa)) khi
        số đồ đọc được >= ngưỡng sell_at, hoặc None. Không đọc số khi sell_at = 0; đọc không chắc (số bay lên che dòng
        số) = chưa bán, xem lại lần sau."""
        c, v = self.cfg, self.vision
        if not c.sell:
            return None
        if v.storage_full(img):
            return 'full', None
        if c.sell_at > 0:
            count = v.storage_count(img)
            if count is not None and count[0] >= c.sell_at:
                return 'at', count
        return None

    def after_loss_checks(self):
        """Đang trong chế độ "sau khi thua": bật cả Mua nâng cấp lẫn Challenge và đã thua từ lần thắng gần nhất."""
        c = self.cfg
        return c.upgrade and c.challenge and self._after_loss

    def check_due(self):
        """Sau khi thua: phải mở bảng Upgrade xem còn thẻ có giá không (kể cả khi nút Upgrade không có mũi tên).
        'due': ngay; 'priced' / 'unsure' (chưa đủ UNSURE_FIGHT_AFTER lần): khi hết UPGRADE_COOLDOWN."""
        if not self.after_loss_checks():
            return False
        if self._verdict == 'due':
            return True
        if self._verdict == 'priced' or (self._verdict == 'unsure' and self._unsure_checks < UNSURE_FIGHT_AFTER):
            return not self.cooling('upgrade')
        return False

    def challenge_allowed_after_loss(self):
        """Sau khi thua chỉ đánh lại khi đã mua hết nâng cấp, hoặc đã UNSURE_FIGHT_AFTER lần liên tiếp không chắc."""
        return self._verdict == 'bought' or (self._verdict == 'unsure'
                                             and self._unsure_checks >= UNSURE_FIGHT_AFTER)

    def retry_mode(self):
        """Thua lúc này thì bấm Retry: đã thua từ lần thắng gần nhất và bảng Upgrade đã chắc chắn mua hết."""
        return self.after_loss_checks() and self._verdict == 'bought'

    def close_request_under_banner(self):
        v = self.vision

        def closable(im):
            return v.popup(im) == 'request' and not v.request_dots_under_banner(im) and v.tap_close_point(im) is not None

        def closed(im):
            return v.popup(im) != 'request'
        self.pause(POPUP_SETTLE)
        img = self.look()
        if closable(img):
            self.trace('reward banner over the Request tabs: closing the popup under it')
            if self.click(v.tap_close_point(img), closable, 'Tap to close', 'request', SPREAD['tap_close'],
                          skip=closed) is not None:
                self._popup_taps, self._popup_away = {'request': 1}, None
                if self.wait_for(closed, ANSWER_WAIT) is not None:
                    self.log(t('log_popup_closed', what=screen_text('request')))
                    return
        self.close_popup('request')

    def next_job(self, img):
        """Việc cần làm trên màn Rèn (đã nhận ra là 'main'), hoặc None. Thứ tự (Đại ca chọn 17/12): bán, FEVER, Mission,
        Request, nâng cấp, Challenge; không có gì mà FEVER đủ lúc Artena mệt thì chờ Artena hồi. Sau khi thua: mở bảng
        Upgrade theo check_due() (không cần mũi tên trên nút) và chỉ bấm Challenge khi challenge_allowed_after_loss()."""
        v, c = self.vision, self.cfg
        if self.sell_due(img):
            return self.sell
        rested_wait = False
        if v.fever_active(img):
            self._fever_tired_misses = 0
        if c.fever and v.fever_ready(img):
            if not v.artena_tired(img):
                return self.fever
            rested_wait = True
        if c.missions and not self.cooling('mission') and v.mission_claimable(img):
            return self.claim_mission
        if c.claim_requests and self._request_idle and not v.request_dot(img) and not v.request_new(img):
            self._request_idle = 0
            self._cool['request'] = min(self._cool.get('request', 0.0), self._request_idle_at + REQUEST_COOLDOWN)
        if c.claim_requests and not self.cooling('request') and not self.requests_done_today() and (v.request_dot(img) or v.request_new(img)):
            return self.claim_request
        if c.upgrade and ((not self.cooling('upgrade') and (v.upgrade_badge(img) or v.upgrade_new(img)))
                          or self.check_due()):
            return self.open_upgrade
        if c.challenge and not self.cooling('challenge') and v.challenge_dots(img) == len(CHALLENGE_DOTS) \
                and (not self.after_loss_checks() or self.challenge_allowed_after_loss()):
            return self.challenge
        return self.wait_rested if rested_wait else None

    def sell(self, img):
        """Kho đầy / đạt ngưỡng sell_at: mở kho -> bấm Sell All -> kiểm kho đã hết "Full" (và khi bán theo ngưỡng: số đồ
        đã giảm, nếu đọc được). Game bỏ qua cú bấm (Xiaomi 12/12) thì bấm lại, tối đa TAPS cú mỗi nút: ô kho khi vẫn màn
        Rèn, vẫn cần bán và chưa bấm Dừng; Sell All khi kho vẫn y nguyên, chưa bấm Dừng, chưa hết giờ. Không bấm gì khác
        trong kho."""
        v = self.vision
        due = self.sell_due(img)
        if not due:
            return
        reason, before = due
        if reason == 'full':
            self.log(t('log_storage_full'))
        self.pause(SETTLE_DEFAULT)

        def due_now(im):
            return v.is_screen(im, 'main') and self.sell_due(im) is not None

        def tapped(_im):
            if reason == 'at':
                self.log(t('log_storage_at', n=before[0], limit=self.cfg.sell_at))
        opened = self.press(STORAGE_TAP, due_now, t('what_storage'), 'main', SPREAD['storage'],
                            lambda im: self.see(im) == 'storage', 'storage_not_open',
                            still=lambda im: not self.stopping and due_now(im), label='storage', tapped=tapped)
        if opened == LEFT:
            self.check_other_screen('storage', 'the storage', t('what_storage'), 'storage_not_open')
        elif opened == GAVE_UP:
            self.trace('storage no longer due after the ignored tap: not selling now')
        if opened != TOOK:
            return
        img = self.settle('storage', STORAGE_PANEL)
        if img is None:
            self.look()
            self.check_other_screen('storage', 'the storage', t('what_storage'), 'storage_changed')
            return
        if not v.sell_all_ready(img):
            raise self.fail('err_unexpected', 'storage_changed', img, what=t('what_storage'),
                            seen=screen_text(self.see(img)))
        pressed = self.click(SELL_ALL, v.sell_all_ready, 'Sell All', 'storage', SPREAD['sell_all'])
        if pressed is not None:
            self.prove_sale(pressed, before)

    def prove_sale(self, pressed, before):
        v = self.vision
        panel, count_strip = small_gray(pressed, STORAGE_PANEL), small_gray(pressed, STORAGE_COUNT_STRIP)
        comebacks = self._comebacks

        def answered(im):
            seen = self.see(im)
            return seen == 'main' or (seen in POPUPS and seen != 'storage')

        def changed(im):
            return (np.abs(small_gray(im, STORAGE_COUNT_STRIP) - count_strip).mean() > STRIP_CHANGED
                    or np.abs(small_gray(im, STORAGE_PANEL) - panel).mean() > PANEL_STILL)
        answer, taps = self.spend_until_proven(SELL_ALL, 'Sell All', 'storage', SPREAD['sell_all'], answered,
                                               lambda im: v.sell_all_ready(im) and not changed(im))
        if answer != TOOK and self.see(self._img) == 'storage' and changed(self._img):
            self.trace('the storage changed but its popup is still open: closing it')
            try:
                self.close_popup('storage')
            except ConnectionLost:
                pass
            answer = self.wait_answer('storage', answered)
        img = self._img
        seen = self.see(img)
        if answer != TOOK:
            if seen == 'storage':
                raise self.fail('err_no_effect', 'sell_failed', img, what='Sell All', n=taps)
            raise self.fail('err_unexpected', 'after_sell', img, what='Sell All', seen=screen_text(seen))
        if self.popup_instead(seen, 'storage', 'the forge after Sell All'):
            return
        full = v.storage_full(img)
        after = None if full or before is None else v.storage_count(img)
        not_less = after is not None and after[0] >= before[0]
        if (full or not_less) and self._comebacks != comebacks:
            self.trace('the connection was lost and the storage is not lower: nothing was sold')
            return
        if full:
            raise self.fail('err_sell_failed', 'sell_failed', img)
        if not_less:
            raise self.fail('err_sell_not_less', 'sell_failed', img, n=after[0])
        self.sold += 1
        self.log(t('log_sold', n=self.sold), 'win')
        self.on_update(self)

    def wait_rested(self, img):
        """FEVER đủ nhưng Artena đang mệt: chờ chút rồi xem lại (không bấm, không chờ cả check_every)."""
        self.trace('FEVER ready but Artena is tired: waiting')
        self.idle(TIRED_RECHECK)

    def fever(self, img):
        """Vòng FEVER đủ 100%: bấm, kiểm Fever đã bật (viền lửa / hết 100%); game bỏ qua cú bấm (vòng vẫn 100%, Artena
        khoẻ) thì bấm lại, tối đa TAPS cú. Game bỏ qua cú bấm vì Artena mệt (vòng thể lực cạn đúng lúc bấm, chạy thật
        12/12) thì không tính là lỗi: vòng chính chờ Artena hồi rồi bấm lại; bị bỏ qua vì mệt FEVER_TIRED_MISSES lần
        liên tiếp thì dừng."""
        v = self.vision
        self.pause(SETTLE_DEFAULT)
        if v.artena_tired(self.look()):
            return
        if self.click(FEVER_TAP, lambda im: v.is_screen(im, 'main') and not v.fever_active(im), 'FEVER', 'main',
                      SPREAD['fever']) is None:
            return
        tired_seen = []

        def ready(im):
            return v.is_screen(im, 'main') and v.fever_ready(im) and not v.artena_tired(im)

        def started(im):
            if self.see(im) != 'main':
                return self._blind_since is None
            if v.artena_tired(im):
                tired_seen.append(True)
            return v.fever_active(im)
        for tries in itertools.count(1):
            answer = self.wait_answer('main', started, since=self._pressed_at, stoppable=True)
            if answer == TOOK:
                break
            if answer == COVERED:
                raise self.hidden_too_long(self._img)
            if self._interrupted:
                return
            if tired_seen:
                self._fever_tired_miss()
                return
            if self.click_again(tries, 'FEVER', FEVER_TAP, ready, 'FEVER', 'main', SPREAD['fever'],
                                lambda im: started(im) or bool(tired_seen)) is None:
                if started(self._img):
                    break
                if tired_seen:
                    self._fever_tired_miss()
                return
            if tries >= TAPS:
                raise self.fail('err_fever_no_effect', 'fever', self._img, n=tries)
        self._fever_tired_misses = 0
        if self.see(self._img) == 'main':
            self.fevers += 1
            self.log(t('log_fever', n=self.fevers), 'win')
            self.on_update(self)
        self.pause(FEVER_SETTLE)

    def _fever_tired_miss(self):
        """Game bỏ qua cú bấm FEVER vì Artena mệt: không phải lỗi; FEVER_TIRED_MISSES lần liên tiếp thì dừng."""
        self._fever_tired_misses += 1
        if self._fever_tired_misses >= FEVER_TIRED_MISSES:
            raise self.fail('err_fever_ignored_tired', 'fever', n=FEVER_TIRED_MISSES)
        self.trace('FEVER tap ignored: Artena is tired, trying again when she has rested')

    def challenge(self, img):
        """Đủ 4/4 điều kiện: mở popup Promotion Rewards, bấm Challenge chỉ khi nút sáng (chắc chắn). Chưa sáng / không
        chắc: đóng popup, ghi log, chờ CHALLENGE_COOLDOWN rồi mới xem lại. Game bỏ qua cú bấm chữ Challenge / nút
        Challenge (màn / popup vẫn y nguyên) thì bấm lại, tối đa TAPS cú mỗi bước. Ngay trước cú bấm mà Challenge đã bắt
        đầu (màn mở đầu / màn đánh): không bấm gì, chờ kết quả như sau một cú bấm Challenge."""
        v = self.vision
        self._challenge_unanswered = False
        self.pause(SETTLE_DEFAULT)
        full = len(CHALLENGE_DOTS)
        begun = []

        def started(im):
            if self.see(im) in RUNNING:
                begun.append(True)
                return True
            return False
        opened = self.press(CHALLENGE_LABEL, lambda im: v.is_screen(im, 'main') and v.challenge_dots(im) == full,
                            t('what_challenge_popup'), 'main', SPREAD['challenge_label'],
                            lambda im: self.see(im) == 'challenge', 'challenge_not_open', skip=started,
                            label='Challenge popup')
        if begun:
            self.challenge_started()
            return
        if opened == LEFT:
            self.check_other_screen('challenge', 'Promotion Rewards', 'Challenge', 'challenge_not_open')
        elif opened == GAVE_UP:
            self.trace('Challenge no longer 4/4 after an ignored tap: not opening now')
        if opened != TOOK:
            return
        img = self.settle('challenge', (388, 438, 576, 502))
        if img is None and self._blind_since is not None:
            return
        state = v.challenge_button(img) if img is not None else None
        if state != 'lit':
            mean, sat, white = v.button_style(img) if img is not None else (0, 0, 0)
            self.log(t('log_challenge_not_lit', mins=f'{CHALLENGE_COOLDOWN / 60:g}'), 'warn')
            self.trace(f'challenge button: state={state} mean={mean:.0f} sat={sat:.0f} white={white}')
            self._cool['challenge'] = time.time() + CHALLENGE_COOLDOWN
            self.close_popup('challenge')
            return
        lit = lambda im: v.popup(im) == 'challenge' and v.challenge_button(im) == 'lit'     # noqa: E731
        pressed = self.press(CHALLENGE_BTN, lit, 'Challenge', 'challenge', SPREAD['challenge_btn'], lambda im: not lit(im),
                             'challenge', skip=started)
        if begun or pressed not in (NOT_TAPPED, LOST):
            self._challenge_unanswered = not begun
            self.challenge_started()

    def challenge_started(self, log=True):
        """Đã bấm Challenge / Retry / Confirm của hộp thoại hỏi lại (hoặc Challenge đã bắt đầu): đếm ngược 3-2-1-START
        (màn lạ) rồi màn đánh 20 s ('challenge_run'): vòng chính chờ, không bấm gì, không làm việc nào khác tới khi thấy
        màn mở đầu / màn đánh / popup kết quả (hoặc hết CHALLENGE_WAIT); popup kết quả do challenge_result xử lý."""
        self._grace_until = self._challenge_pending = self.game_time() + CHALLENGE_WAIT
        if log:
            self.log(t('log_challenge_started'))

    def challenge_result(self, kind):
        """Popup kết quả Challenge: chờ popup đứng yên (nút đã hiện xong), rồi bấm; popup còn y nguyên thì bấm lại, tối
        đa TAPS cú. Thắng -> Confirm, đếm lại từ đầu. Thua (đếm mỗi popup một lần, ngay khi cú bấm có tác dụng):
        - retry_mode() (đã thua từ lần thắng trước và bảng Upgrade chắc chắn đã mua hết), chưa tới lần thua thứ
          LOSS_STREAK_MAX, không Dừng / Tạm dừng / hết giờ -> Retry (allow=('retry_popup',)); hộp thoại hỏi lại (nếu có)
          do vòng chính bấm Confirm trong CHALLENGE_WAIT giây sau đó;
        - còn lại -> Back, đánh lại sau ít nhất CHALLENGE_RETRY giây và (bật Mua nâng cấp) sau khi xem bảng Upgrade;
          thua LOSS_STREAK_MAX lần liên tiếp thì dừng báo lỗi (sau cú Back)."""
        v = self.vision
        won = kind == 'challenge_success'
        self._challenge_pending = 0.0
        self._retry_until, self._after_retry = 0.0, False
        if self.settle(kind, RESULT_BUTTONS_REGION, hold=POPUP_SETTLE) is None:
            return
        came_back = self.forget_result(kind)
        use_retry = (not won and self.retry_mode() and self._loss_streak + 1 < LOSS_STREAK_MAX and not self.stopping
                     and not self.pause_requested and not self.time_up())
        if won:
            point, what, spread, allow = CONFIRM_BTN, 'Confirm', SPREAD['confirm_btn'], ()
        elif use_retry:
            point, what, spread, allow = RETRY_BTN, 'Retry', SPREAD['retry_btn'], ('retry_popup',)
        else:
            point, what, spread, allow = BACK_BTN, 'Back', SPREAD['back_btn'], ()
        pressed = self.press(point, lambda im: v.popup(im) == kind, what, kind, spread, lambda im: v.popup(im) != kind,
                             'challenge_result', allow=allow, popup=kind)
        if pressed == LOST or (pressed == NOT_TAPPED and not came_back):
            return
        self._grace_until = self.game_time() + CHALLENGE_WAIT
        self._counted_result = kind
        if won:
            self.challenges += 1
            self._loss_streak, self._after_loss = 0, False
            self._verdict, self._unsure_checks = 'due', 0
            self.log(t('log_challenge_won', n=self.challenges), 'win')
        elif use_retry:
            self.challenge_fails += 1
            self._loss_streak += 1
            self._retry_until, self._after_retry = self.game_time() + CHALLENGE_WAIT, not self._interrupted
            self.challenge_started(log=False)
            self.log(t('log_challenge_lost_retry', n=self.challenge_fails, streak=self._loss_streak), 'warn')
        else:
            self.challenge_fails += 1
            self._loss_streak += 1
            self._after_loss = True
            self._verdict_logged = None
            if self.cfg.upgrade:
                self._verdict, self._unsure_checks = 'due', 0
            self._cool['challenge'] = time.time() + CHALLENGE_RETRY
            self.log(t('log_challenge_lost', n=self.challenge_fails, streak=self._loss_streak,
                       secs=f'{CHALLENGE_RETRY:g}'), 'warn')
            if self._loss_streak >= LOSS_STREAK_MAX:
                self.on_update(self)
                raise self.fail('err_challenge_lost_streak', 'challenge_lost_streak', n=LOSS_STREAK_MAX)
        self.on_update(self)

    def forget_result(self, kind):
        if self._counted_result != kind:
            return False
        self._counted_result = None
        self.trace('the result popup is back: its last tap did not work')
        if kind == 'challenge_success':
            self.challenges -= 1
        else:
            self.challenge_fails -= 1
            self._loss_streak -= 1
        return True

    def claim_mission(self, img):
        """Thẻ Mission sáng viền: nhìn lại cho chắc (viền nhấp nháy nên nhìn tối đa MISSION_PULSE giây), bấm thẻ, kiểm thẻ
        đã đổi (thẻ vẫn y nguyên, vẫn sáng viền thì bấm lại, tối đa TAPS cú). Hết hoạt cảnh (MISSION_SETTLE giây) mới nhận
        Mission kế tiếp; việc khác làm ngay."""
        v = self.vision
        before = []
        self.pause(MISSION_LOOK)

        def claimable(im):
            return v.is_screen(im, 'main') and v.mission_claimable(im)

        def changed(im):
            return mission_changed(before[0], im)
        img = self.wait_for(lambda im: claimable(im) or not v.is_screen(im, 'main'), MISSION_PULSE)
        if img is None or not claimable(img):
            return
        pressed = self.press(MISSION_TAP, claimable, t('what_mission'), 'main', SPREAD['mission'],
                             lambda im: changed(im) if self.see(im) == 'main' else self._blind_since is None, 'mission',
                             still=lambda im: claimable(im) and not changed(im), allow=('mission',), label='Mission card',
                             tapped=before.append)
        if pressed == GAVE_UP:
            self.trace('Mission card not glowing on the check before tapping again: back to the main loop')
        if pressed != TOOK or self.see(self._img) != 'main':
            return
        self.missions += 1
        self.log(t('log_mission', n=self.missions), 'win')
        self.on_update(self)
        self._cool['mission'] = time.time() + MISSION_SETTLE

    def requests_done_today(self):
        """Đã nhận hết Request trong ngày trong game hiện tại của máy chủ đang chọn (thẻ trái nhất đã "Complete"; đổi
        ngày / đổi máy chủ: chưa). Ghi log một lần mỗi ngày trong lượt chạy."""
        day, reset = game_day(self.cfg.server)
        if self.cfg.request_day != day:
            return False
        if self._request_day_logged != day:
            self._request_day_logged = day
            self.log(t('log_request_done_today', time=reset))
        return True

    def request_left(self, img):
        return self.see(img) != 'request' and self._blind_since is None

    def request_claimed(self, img):
        v = self.vision
        dots = v.request_claimable_dots if v.request_tab(img) else v.request_dots_under_banner
        gone = self.see(img) == 'request' and not dots(img)
        self._dots_gone_since = lasting(self._dots_gone_since, gone, self._frame_at)
        return self.request_left(img) or (gone and self._frame_at - self._dots_gone_since >= REQUEST_CONFIRM)

    def request_all_complete(self):
        """Popup Request (tab Daily Delivery): chờ các thẻ đứng yên (thẻ vừa nhận dời về cuối danh sách) với kết quả
        đọc dấu "Complete" giữ nguyên PANEL_HOLD giây, rồi xem lại trên một ảnh mới sau REQUEST_CONFIRM giây. True chỉ
        khi chắc chắn: cả hai ảnh đều là popup Request không còn chấm, thẻ trái nhất "Complete", các thẻ không đổi;
        None khi popup đã rời đi hoặc vừa nhận xong mà banner che tab; mọi trường hợp khác False (không khoá ngày: có thể mở lại, không bỏ sót thưởng)."""
        v = self.vision
        img = self.settle_request(REQUEST_CARDS_REGION, v.request_leftmost_complete)
        if img is None:
            return None
        if v.request_claimable_dots(img) or not v.request_leftmost_complete(img):
            return False
        self._stop_now.wait(REQUEST_CONFIRM)
        again = self.wait_request_tab()
        if not self.request_open(again):
            return None
        still = np.abs(small_gray(again, REQUEST_CARDS_REGION) - small_gray(img, REQUEST_CARDS_REGION)).mean()
        return still <= PANEL_STILL and not v.request_claimable_dots(again) and v.request_leftmost_complete(again)

    def request_day_done(self, day):
        """Mọi thẻ Daily Delivery trong ngày `day` (ngày trong game lúc bấm mở popup) đã nhận: nhớ ngày đó (lưu vào
        settings.json) để không mở Request lại tới giờ reset của máy chủ, ghi log "đã nhận Request hôm nay" ngay (một
        lần mỗi ngày). Đã qua giờ reset trong lúc đọc popup (dấu "Complete" là của hôm qua): không nhớ gì, chờ
        REQUEST_COOLDOWN rồi mới mở lại (không lấy dấu cũ làm dấu của ngày mới)."""
        if game_day(self.cfg.server)[0] != day:
            self.trace('daily reset while the Request popup was open: day not stored')
            self._cool['request'] = time.time() + REQUEST_COOLDOWN
            return
        self.cfg.request_day = day
        try:
            self.cfg.save()
        except OSError as e:
            self.trace(f'could not save request_day: {e}')
        self.requests_done_today()

    def claim_request(self, img):
        """Nút Request có chấm cam: mở popup (cú bấm duy nhất được vào vùng 'request'), bấm vào thẻ đã xong trái nhất
        (game nhận hết các thẻ đã xong cùng lúc), chờ popup hết chấm liên tục REQUEST_CONFIRM giây (một khung lẻ thiếu
        chấm không tính là đã nhận), đóng popup. Game bỏ qua cú bấm nút / thẻ (vẫn màn Rèn có chấm / chấm vẫn đúng trên
        thẻ đó) thì bấm lại, tối đa TAPS cú mỗi bước. Sau khi nhận (hoặc khi không có gì để nhận): thẻ trái nhất
        "Complete" chắc chắn (request_all_complete) thì nhớ ngày, không mở lại tới giờ reset; không thì REQUEST_COOLDOWN
        giây sau mới xem lại (nút có chấm lại là nhận tiếp; mở liền nhau mà không có gì để nhận thì chờ gấp đôi mỗi lần,
        tối đa REQUEST_COOLDOWN_MAX). Không bấm tab, ô thưởng hay đồng hồ."""
        v = self.vision
        day = game_day(self.cfg.server)[0]
        self.pause(SETTLE_DEFAULT)
        opened = self.press(REQUEST_TAP, lambda im: v.is_screen(im, 'main') and (v.request_dot(im) or v.request_new(im)),
                            t('zone_request'), 'main', SPREAD['request_btn'], lambda im: self.see(im) == 'request',
                            'request_not_open', allow=('request',), skip=lambda im: v.is_screen(im, 'main'),
                            label='Request button')
        if opened == LEFT:
            self.check_other_screen('request', 'the Request popup', t('zone_request'), 'request_not_open')
        elif opened == GAVE_UP:
            self.trace('Request button dot gone after an ignored tap: not opening now')
        if opened != TOOK:
            return
        img = self.settle_request(REQUEST_BAND, mark=lambda im: next(iter(v.request_claimable_dots(im)), None))
        if img is None:
            self.look()
            self.check_other_screen('request', 'the Request popup', t('zone_request'), 'request_changed')
            return
        dots = v.request_claimable_dots(img)
        if not dots:
            done = self.request_all_complete()
            if done is None:
                self._cool['request'] = time.time() + REQUEST_COOLDOWN
                return
            if done:
                self.request_day_done(day)
            else:
                wait = min(REQUEST_COOLDOWN * 2 ** min(self._request_idle, 8), REQUEST_COOLDOWN_MAX)
                self._cool['request'] = time.time() + wait
                self._request_idle += 1
                self._request_idle_at = time.time()
                self.log(t('log_request_none', mins=f'{wait / 60:g}'))
            self.close_popup('request')
            return
        card = (min(dots[0] + REQUEST_CARD_DX, REQUEST_CARD_MAX_X), REQUEST_CARD_Y)
        card_ok = lambda im: self.request_open(im) and any(abs(x - dots[0]) <= REQUEST_DOT_TOL     # noqa: E731
                                                           for x in v.request_claimable_dots(im))
        self._dots_gone_since = None
        claimed = self.press(card, card_ok, t('what_request_card'), 'request', SPREAD['request_card'], self.request_claimed,
                             'request_card', skip=self.request_open, label='Request card', rest=self._stop_now.wait)
        if claimed == LOST:
            return
        if claimed == NOT_TAPPED:
            if v.popup(self._img) != 'request':
                return
            self.trace('request dots moved before the tap: not claiming now')
            self._cool['request'] = time.time() + REQUEST_COOLDOWN
            self.close_popup('request')
            return
        if claimed == GAVE_UP:
            claimed = self.wait_answer('request', self.request_claimed, rest=self._stop_now.wait)
            if claimed == COVERED:
                raise self.hidden_too_long(self._img)
            if self._interrupted and claimed != TOOK:
                return
        if self.see(self._img) != 'request':
            self._cool['request'] = time.time() + REQUEST_COOLDOWN
            return
        if claimed != TOOK:
            self._cool['request'] = time.time() + REQUEST_COOLDOWN
            self.log(t('log_request_unchanged', mins=f'{REQUEST_COOLDOWN / 60:g}'), 'warn')
        else:
            self.requests += 1
            self._request_idle = 0
            self.log(t('log_request', n=self.requests), 'win')
            self.on_update(self)
            self._claimed_now = True
            try:
                done = self.request_all_complete()
            finally:
                self._claimed_now = False
            if done is None:
                self._cool['request'] = time.time() + REQUEST_COOLDOWN
                if self.banner_over_request(self._img):
                    self.close_request_under_banner()
                return
            if done:
                self.request_day_done(day)
            else:
                self._cool['request'] = time.time() + REQUEST_COOLDOWN
        self.close_popup('request')

    def open_upgrade(self, img):
        """Mở bảng Upgrade (nút có mũi tên / huy hiệu "N", hoặc sau khi thua: check_due()) rồi upgrade_pass()."""
        v = self.vision
        self.pause(SETTLE_DEFAULT)
        forced = self.check_due()
        ready = lambda im: v.is_screen(im, 'main') and (v.upgrade_badge(im) or v.upgrade_new(im) or self.check_due())  # noqa: E731
        opened = self.press(UPGRADE_BTN, ready, 'Upgrade', 'main', SPREAD['upgrade_btn'],
                            lambda im: self.see(im) == 'upgrade', 'upgrade_not_open')
        if opened == LEFT:
            self.check_other_screen('upgrade', 'the Upgrade panel', 'Upgrade', 'upgrade_not_open')
        elif opened == GAVE_UP:
            self.trace('Upgrade panel check: panel not open after an ignored tap, looking again later'
                       if forced else 'Upgrade arrow gone after an ignored tap: not opening now')
        elif opened == TOOK:
            self.upgrade_pass()

    def upgrade_pass(self):
        """Bảng Upgrade đang mở: bấm nút giá của thẻ có mũi tên cam đầu tiên (từ trái), chờ thẻ đổi và danh sách xếp
        lại xong, xem lại; hết mũi tên thì đóng bảng. Game tự dồn thẻ còn mua được sang trái nên không kéo danh sách. Sau
        khi thua (after_loss_checks): đọc upgrades_left ở ảnh đứng yên đầu tiên không có mũi tên (r1) và ảnh mới sau
        ARROW_LOOK (r2) để kết luận còn thẻ có giá không (set_verdict); mỗi lần mua -> 'due' (xem lại ngay)."""
        v = self.vision
        bought, interrupted = 0, False
        verdict_on = self.after_loss_checks()
        reads = []
        moved = 0
        ready = None
        for _ in range(MAX_UPGRADE_TAPS):
            img, ready = (ready, None) if ready is not None else (self.settle('upgrade', PANEL_REGION), None)
            if img is None:
                return
            if self.stopping or self.pause_requested:
                interrupted = True
                break
            arrows = v.price_arrows(img)
            if not arrows:
                look = self.wait_for(lambda im: self.see(im) != 'upgrade' or bool(v.price_arrows(im)), ARROW_LOOK)
                if look is not None and self.see(look) != 'upgrade':
                    return
                if look is not None:
                    img, arrows = look, v.price_arrows(look)
            if not arrows:
                if verdict_on:
                    self.panel_read(img, reads)
                    again = self.look()
                    if self.see(again) != 'upgrade':
                        return
                    self.panel_read(again, reads)
                break
            ax, ay = arrows[0]
            before = img
            point = (ax + PRICE_TAP_DX, PRICE_TAP_Y)
            pressed = self.click(point, lambda im: v.is_screen(im, 'upgrade') and (
                                 any(abs(p[0] - ax) <= 6 for p in v.price_arrows(im)) or not card_changed(before, im, ax)),
                                 t('what_upgrade_card'), 'upgrade', SPREAD['price'],
                                 skip=lambda im: moved < UPGRADE_MOVED_RETRIES and v.is_screen(im, 'upgrade'))
            if pressed is None:
                if moved >= UPGRADE_MOVED_RETRIES and v.is_screen(self.look(), 'upgrade'):
                    raise self.fail('err_screen_changed', 'screen_changed', self._img, what=t('what_upgrade_card'))
                moved += 1
                self.trace('upgrade cards moved before the tap: looking again')
                continue
            moved = 0
            self.prove_upgrade(point, before, pressed, ax)
            bought += 1
            if verdict_on:
                self._verdict, self._unsure_checks = 'due', 0
            self.upgrades += 1
            self.log(t('log_upgraded', n=self.upgrades))
            self.on_update(self)
            if self.see(self._img) != 'upgrade':
                return
            ready = self._img
        else:
            self.log(t('log_upgrade_cap', n=MAX_UPGRADE_TAPS), 'warn')
        if not bought and not interrupted:
            self._cool['upgrade'] = time.time() + UPGRADE_COOLDOWN
            if verdict_on:
                self.set_verdict(reads)
            else:
                self.log(t('log_upgrade_none', mins=f'{UPGRADE_COOLDOWN / 60:g}'))
        self.close_upgrade()

    def prove_upgrade(self, point, before, pressed, ax):
        def other_card(im):
            return card_changed(before, im, ax) and card_changed(pressed, im, ax)

        def proven(im):
            if self.see(im) in POPUPS:
                return True
            if self.see(im) != 'upgrade' or not other_card(im):
                return False
            still = self.settle('upgrade', PANEL_REGION)
            return self.see(self._img) in POPUPS or (still is not None and other_card(still))
        answer, taps = self.spend_until_proven(point, t('what_upgrade_card'), 'upgrade', SPREAD['price'], proven,
                                               lambda im: self.see(im) == 'upgrade' and not card_changed(before, im, ax),
                                               label='upgrade card')
        if answer != TOOK:
            raise self.fail('err_upgrade_no_change', 'upgrade_no_change', self._img, n=taps)

    def panel_read(self, img, reads):
        """Một lần đọc upgrades_left (True / False / None) sau khi thua, thêm vào `reads`. Thấy thẻ có giá trong khi
        đang tin là đã mua hết / không chắc: 'priced' ngay (kết luận sai tự sửa khi thấy giá)."""
        left = self.vision.upgrades_left(img)
        reads.append(left)
        self.trace(f'upgrade panel read r{len(reads)}: {left}')
        if left is True and self._verdict in ('bought', 'unsure'):
            self._verdict, self._unsure_checks = 'priced', 0
        return left

    def set_verdict(self, reads):
        """Cuối lượt xem bảng sau khi thua, không mua được gì và không bị ngắt: có lần đọc True -> 'priced'; cả r1, r2
        đều False -> 'bought' (lần thua sau bấm Retry); còn lại -> 'unsure' (UNSURE_FIGHT_AFTER lần liên tiếp thì vẫn
        đánh Challenge, thua bấm Back). Dòng log chỉ ghi khi kết luận khác lần ghi trước kể từ lần thua gần nhất."""
        if any(r is True for r in reads):
            self._verdict, self._unsure_checks = 'priced', 0
            stage, text = 'priced', t('log_upgrades_left')
        elif len(reads) >= 2 and all(r is False for r in reads):
            self._verdict, self._unsure_checks = 'bought', 0
            stage, text = 'bought', t('log_upgrades_all_bought')
        else:
            self._verdict = 'unsure'
            self._unsure_checks += 1
            if self._unsure_checks < UNSURE_FIGHT_AFTER:
                stage, text = 'unsure', t('log_upgrades_unsure', mins=f'{UPGRADE_COOLDOWN / 60:g}')
            else:
                stage, text = 'unsure_fight', t('log_upgrades_unsure_fight')
        self.trace(f'upgrade verdict {self._verdict} (reads {reads}, unsure {self._unsure_checks})')
        if stage != self._verdict_logged:
            self._verdict_logged = stage
            self.log(text)

    def close_upgrade(self):
        """Đóng bảng Upgrade bằng cách chạm chỗ trống phía trên bảng, kiểm đã về màn Rèn; bảng vẫn mở thì chạm lại (tối
        đa TAPS cú)."""
        self.pause(SETTLE_DEFAULT)
        if self.press(UPGRADE_CLOSE, lambda im: self.vision.is_screen(im, 'upgrade'), t('what_close_upgrade'), 'upgrade',
                      SPREAD['close_upgrade'], lambda im: self.see(im) in ('main',) + POPUPS, 'upgrade_not_closed',
                      label='close Upgrade') == LEFT:
            self.check_other_screen('main', 'the forge', t('what_close_upgrade'), 'upgrade_not_closed')

    def idle(self, secs):
        """Không có việc: chờ `secs` giây (Dừng / Tạm dừng cắt ngang ngay)."""
        deadline = time.time() + (min(secs, LOSS_REST) if self.loss_open else secs)
        while time.time() < deadline and not self.stopping and not self._pause.is_set():
            self.check_stop()
            self._stop_now.wait(min(0.2, max(0.0, deadline - time.time())))

    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _loop(self):
        img = self.grab()
        while self.see(img) == 'covered' and self._words_since is not None:
            self.nap(LOOP_SLEEP)
            img = self.grab()
        first = self.see(img)
        if first not in ('main', 'upgrade') + RUNNING + POPUPS + RESULTS:
            raise self.fail('err_not_forge', 'not_forge', img)
        self.log(t('log_begin', jobs=jobs_text(self.cfg), secs=f'{self.cfg.check_every:g}'))
        if self.cfg.max_minutes > 0:
            self.log(t('log_time_limit', mins=f'{self.cfg.max_minutes:g}'))
        while True:
            try:
                self._play()
            except ConnectionLost:
                pass

    def _play(self):
        v = self.vision
        idle_logged, last, run_since, pend_logged = False, 'start', None, False
        while True:
            img = self.look()
            s = self.see(img)
            self.screen_name = s
            if s != last:
                self.trace(f'screen {s}')
                last = s
            if self.stopping and s not in POPUPS + RESULTS + ('upgrade',):
                raise StopRequested()
            if s not in RUNNING:
                run_since = None
            if s not in (None, 'covered') + RESULTS:
                self._counted_result = None
            if s not in (None, 'covered', *self._popup_taps):
                self._popup_taps = {}
            if s not in (None, 'covered') + RUNNING:
                self._fight_since = None
            if s in RUNNING + RESULTS:
                self._challenge_pending, self._challenge_unanswered, self._challenges_ignored = 0.0, False, 0
            elif self._challenge_pending and self.game_time() >= self._challenge_pending:
                self._challenge_pending = 0.0
            if s == 'challenge':
                self._challenges_ignored += self._challenge_unanswered
                self._challenge_unanswered = False
                if self._challenges_ignored >= TAPS and not self._challenge_pending:
                    raise self.fail('err_no_effect', 'challenge', img, what='Challenge', n=TAPS)
            if self._challenge_pending and s in ('main', 'upgrade') + POPUPS:
                if not pend_logged:
                    self.trace(f'{s} right after the Challenge press: waiting for the Challenge, tapping nothing')
                    pend_logged = True
                self._stop_now.wait(LOOP_SLEEP)
                continue
            pend_logged = False
            if s in RESULTS:
                idle_logged = False
                self.challenge_result(s)
            elif s in RUNNING:
                idle_logged = False
                now = self._frame_at - self._lost_secs
                run_since, self._fight_since = run_since or now, self._fight_since or now
                if now - run_since > CHALLENGE_RUN_MAX or now - self._fight_since > CHALLENGE_RUN_MAX + UNKNOWN_WAIT:
                    raise self.fail('err_challenge_stuck', 'challenge_stuck', img, secs=f'{CHALLENGE_RUN_MAX:g}')
                self._stop_now.wait(CHALLENGE_SLEEP)
            elif s in POPUPS:
                idle_logged = False
                self.close_popup(s)
                if s == 'levelup' and self._after_loss:
                    self._verdict, self._unsure_checks = 'due', 0
            elif s == 'upgrade':
                idle_logged = False
                if self.cfg.upgrade and not self.pause_requested:
                    self.upgrade_pass()
                else:
                    self.close_upgrade()
            elif s == 'main':
                if self._after_retry:
                    raise self.fail('err_unexpected', 'after_retry', img, what='Retry', seen=screen_text('main'))
                if self.time_up():
                    raise self.time_is_up()
                if self.pause_point():
                    continue
                if self._on_activity and time.time() >= self._activity_next:
                    if v.storage_full(img) or v.storage_count(img) is not None:
                        self._activity_next = time.time() + ACTIVITY_RETRY
                        try:
                            self._on_activity('emulator' if self.adb else 'steam')
                        except Exception:
                            pass
                job = self.next_job(img)
                if job:
                    idle_logged = False
                    job(img)
                    continue
                if not idle_logged:
                    self.log(t('log_idle', secs=f'{self.cfg.check_every:g}'))
                    idle_logged = True
                mission_in = self._cool['mission'] - time.time() if self.cfg.missions and self.cooling('mission') else None
                self.idle(self.cfg.check_every if mission_in is None else min(self.cfg.check_every, mission_in))
            else:
                ask = v.retry_confirm(img) if self.game_time() < self._retry_until else None
                if ask is not None:
                    self.forget_waits()
                    self._counted_result = None
                if ask == 'lit':
                    self.confirm_retry()
                    continue
                self.stop_waiting(img)
                self._stop_now.wait(LOOP_SLEEP)

    def confirm_retry(self):
        v = self.vision

        def lit(im):
            return v.retry_confirm(im) == 'lit'
        if self.press(RETRY_CONFIRM_BTN, lit, 'Confirm', 'covered', SPREAD['retry_confirm'],
                      lambda im: v.retry_confirm(im) is None, 'retry_confirm',
                      shown=lambda im: v.retry_confirm(im) is not None, skip=lambda im: not lit(im),
                      popup='retry_confirm') not in (TOOK, GAVE_UP):
            return
        self.challenge_started(log=False)
        self._retry_until = self._challenge_pending
        self.log(t('log_retry_confirm'))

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
                self.trace(f'start window={self.win.content_width()}px check_every={self.cfg.check_every} '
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
        except Exception as e:
            self.outcome, self.result = 'failed', t('err_unexpected_error', err=repr(e))
            self.log(self.result, 'error')
            self._on_crash(e)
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
        row = {'started': f'{self.started:%Y-%m-%d %H:%M:%S}', 'minutes': f'{self.elapsed() / 60:.1f}',
               'sold': self.sold, 'upgrades': self.upgrades, 'fevers': self.fevers, 'challenges': self.challenges,
               'outcome': self.outcome or '', 'result': self.result or '', 'missions': self.missions,
               'requests': self.requests}
        try:
            new = not os.path.exists(HISTORY)
            if not new:
                upgrade_history_header()
            with open(HISTORY, 'a', newline='', encoding='utf-8') as f:
                w = csv.DictWriter(f, fieldnames=HISTORY_FIELDS)
                if new:
                    w.writeheader()
                w.writerow(row)
        except OSError:
            pass


def upgrade_history_header():
    """history.csv của bản cũ thiếu cột mới (vd. 'missions', 'requests'): viết lại với tiêu đề HISTORY_FIELDS, giữ nguyên các dòng."""
    with open(HISTORY, encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        if reader.fieldnames == HISTORY_FIELDS:
            return
        rows = list(reader)
    with open(HISTORY, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=HISTORY_FIELDS, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)


def read_history(limit=200):
    """Các lần chạy gần nhất (mới nhất trước)."""
    try:
        with open(HISTORY, encoding='utf-8', newline='') as f:
            rows = list(csv.DictReader(f))
    except OSError:
        return []
    rows.reverse()
    return rows[:limit] if limit else rows


if __name__ == '__main__':
    print("Artena's Idle Forge engine: run app.py for the window, or tests/run_tests.py for the tests.")
    sys.exit(0)
