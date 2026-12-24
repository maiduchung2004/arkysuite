"""Engine tự động refresh Secret Shop cho Epic Seven bản Steam (PC client).

- Chụp màn hình ngầm bằng PrintWindow (cửa sổ game có thể bị che, không cần focus).
- Click ngầm bằng PostMessage vào cửa sổ game (không chiếm chuột thật).
- Mọi tọa độ tính trên khung chuẩn BASE_W x BASE_H (shared/base_frame.py) rồi quy đổi theo kích thước cửa sổ hiện tại,
  nên có thể đổi kích thước cửa sổ game bất cứ lúc nào.
"""
from __future__ import annotations

import collections
import csv
import ctypes
import glob
import io
import os
import random
import shutil
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime

import cv2
import numpy as np
import pywintypes
import win32process

from i18n import t
from adb_game import restore_emulator
from bot_base import DiagBuffer, prepare_emulator, template_best
from ocr import NumberReader
import steam_window
from steam_window import (BASE_W, BASE_H, CLICK_HOLD, CLICK_MOVE_DELAY, CONN_BAND_ROW, CONN_EDGES,  # noqa: F401
                          CONN_PLAIN_Y, CONNECTION_TAP, MIN_SHARP_W, connection_band, connection_plain, imread,
                          imwrite, imwrite_jpg, keep_awake, process_elevated)
from steam_window import is_elevated as self_elevated

ROOT = os.path.dirname(os.path.abspath(__file__))
LEGACY_DATA = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else ROOT
_LOCAL = os.environ.get('LOCALAPPDATA')
OLD_DATA = os.path.join(_LOCAL, 'E7SecretShop') if _LOCAL else None
DATA = os.path.join(_LOCAL, 'Arkysuite', 'secret-shop') if _LOCAL else LEGACY_DATA
ASSETS = os.path.join(ROOT, 'assets')
LOGS = os.path.join(DATA, 'logs')

TOPBAR_REGION = (377, 0, BASE_W, 50)
RES_Y = (14, 37)
ICON_REGION = (402, 0, 497, BASE_H)
BUY_BTN_X = 894
BUY_BTN_DY = 46
BUY_COLOR_X = (815, 924)
REFRESH_BTN = (164, 495)
REFRESH_CONFIRM = (560, 345)
REFRESH_CANCEL = (400, 345)
BUY_CONFIRM = (612, 382)
BUY_CANCEL = (361, 382)
LIST_POINT = (636, 298)
POPUP_ICON_REGION = (337, 198, 487, 329)
SHOP_MARK_REGION = (99, 452, 319, 533)
BUY_POPUP_REGION = (298, 139, 676, 219)
REFRESH_POPUP_REGION = (337, 198, 627, 289)
MOTION_COLUMNS = ((417, 489), (795, 939))
MOTION_Y = (75, 517)
STILL_DIFF = 3.0
COIN_REGION = (790, 0, 845, BASE_H)
LIST_TOP_COIN_Y = 71
LIST_BOTTOM_COIN_Y = 452
ANSWER_WAIT = 2.5
TAPS = 3
BUTTON_GONE = 0.5
COVERED_WAIT = 15.0
STILL_WAIT = 30.0
UNKNOWN_WAIT = 60.0
CONNECTION_WAIT = 60.0
CONNECTION_TAP_EVERY = 5.0
SERVER_TIMEOUT = COVERED_WAIT
OPEN_SHOP_WAIT = 10.0
SETTLE_WAIT = 1.5
LIST_WAIT = 4.0
READ_WAIT = 4.0
READ_WAIT_AGAIN = 1.0
BANNER_WAIT = 8.0
MISMATCH_AFTER = 1.5
UNREAD_AFTER = 2.0
SCROLL_TRIES = 7
BUTTON_DIFF = 8.0
BALANCE_REGION = (377, 14, BASE_W, 37)
BALANCE_DIFF = 16
CONN_RETRY_REGION = (397, 303, 567, 383)
COIN_TO_BUY = 51
ICON_X, ICON_SIZE = 421, 57
NEW_LIST_ICON_DIFF = 15
POST_BUY_SETTLE = 1.5
POST_BUY_SETTLE_ADB = 2.0
SOLD_RECHECK = 0.5
RECENT_FRAMES, RECENT_EVERY = 34, 0.5
DIAG_MAX_IMAGES = 300
DIAG_KEEP_RUNS = 5
NUMBER_ERROR = 'number-error'
HISTORY_PENDING = 'history_pending.csv'
SCROLL_SETTLE = 0.02
MIN_CONTENT_W = 720
WAIT_USER_TIMEOUT = 300.0
POINTER_STILL = 1.0
POINTER_TIMEOUT = 10.0
TAP_DELAY = (0.10, 0.20)
TAP_HOLD = (0.10, 0.20)
TAP_BOX = 0.8
BUY_ROW_BOX = (865, 1, 136, 38)
BUTTON_BOXES = {
    REFRESH_BTN: (163, 496, 224, 46),
    REFRESH_CONFIRM: (560, 345, 148, 45),
    REFRESH_CANCEL: (400, 345, 148, 45),
    BUY_CONFIRM: (561, 382, 226, 44),
    BUY_CANCEL: (361, 382, 147, 44),
}
LIST_TOP_Y = 55
TAP_OFFSET_WIDE = (40, 10)
SCROLL_OFFSET = (25, 25)

ITEMS = {
    'covenant': {'name': 'Covenant Bookmarks', 'price': 184_000},
    'mystic': {'name': 'Mystic Medals', 'price': 280_000},
    'friendship': {'name': 'Friendship Points', 'price': 18_000},
}
REFRESH_COST = 3

ITEM_THRESHOLD = 0.70
SCREEN_THRESHOLD = 0.75
POPUP_ITEM_THRESHOLD = 0.80
CONN_RETRY_THRESHOLD = 0.80
POPUP_RECHECK = 1.0

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass


def move_old_data(old=None, new=None):
    """Chuyển dữ liệu ở %LOCALAPPDATA%\\E7SecretShop (đến bản 2.3.0) sang DATA một lần. Mỗi mục chưa có ở DATA được dời
    (đổi tên, cùng ổ đĩa nên không mất gì giữa chừng); dời không được (file đang mở) thì chép, giữ bản cũ. Không ghi đè thứ đã có
    ở DATA. Thư mục cũ trống thì xoá. Trả về True nếu đã chuyển ít nhất một mục."""
    old, new = old or OLD_DATA, new or DATA
    if not old or not os.path.isdir(old) or os.path.normcase(os.path.abspath(old)) == os.path.normcase(os.path.abspath(new)):
        return False
    moved = False
    try:
        os.makedirs(new, exist_ok=True)
        for name in os.listdir(old):
            src, dst = os.path.join(old, name), os.path.join(new, name)
            if os.path.lexists(dst):
                continue
            try:
                os.rename(src, dst)
            except OSError:
                part = dst + '.part'
                shutil.rmtree(part, ignore_errors=True)
                if os.path.isdir(src):
                    shutil.copytree(src, part)
                else:
                    shutil.copy2(src, part)
                os.rename(part, dst)
            moved = True
        os.rmdir(old)
    except OSError:
        pass
    return moved


def migrate_data(old=None, new=None):
    """Bản trước lưu settings.json và logs/ cạnh chương trình: chép sang DATA một lần.
    Không xoá bản cũ, không ghi đè thứ đã có ở DATA. Trả về danh sách thứ đã chép."""
    old, new = old or LEGACY_DATA, new or DATA
    if os.path.normcase(os.path.abspath(old)) == os.path.normcase(os.path.abspath(new)):
        return []
    copied = []
    try:
        os.makedirs(new, exist_ok=True)
        src, dst = os.path.join(old, 'settings.json'), os.path.join(new, 'settings.json')
        if os.path.isfile(src) and not os.path.exists(dst):
            shutil.copy2(src, dst)
            copied.append('settings.json')
        src, dst = os.path.join(old, 'logs'), os.path.join(new, 'logs')
        if os.path.isdir(src) and not os.path.exists(dst):
            shutil.copytree(src, dst)
            copied.append('logs')
    except OSError:
        pass
    return copied


class BotError(Exception):
    """Lỗi khiến bot phải dừng (màn hình lạ, thao tác không có tác dụng...)."""


class WindowProblem(BotError):
    """Cửa sổ game bị thu nhỏ / tràn ra ngoài màn hình / quá nhỏ mà bot không chờ người dùng sửa (wait_user=False, quét
    thử). Chữ của lỗi là chữ khi chạy (err_minimized...); scan_once đổi sang chữ của quét thử (_scan_error). `kind`:
    'wait_minimized' / 'wait_offscreen' / 'wait_small' (như Stats.status); `width`: bề rộng vùng game khi quá nhỏ."""

    def __init__(self, msg, kind, width=None):
        super().__init__(msg)
        self.kind, self.width = kind, width


class ShopTimeUp(Exception):
    pass


class ShopWasAway(Exception):
    pass


class StopRequested(Exception):
    """Người dùng bấm Dừng trong lúc bot đang chờ (không phải lỗi)."""


class GameWindow(steam_window.GameWindow):
    """Cửa sổ game bản Steam (shared/steam_window.py) với cách chạy riêng của Secret Shop: không chụp khi một phần vùng
    game nằm ngoài màn hình, click khi không có vùng game báo err_minimized, lỗi là BotError theo ngôn ngữ đang chọn."""
    CHECK_OFFSCREEN = True
    NO_RECT_ERROR = 'err_minimized'
    WHEEL_INTERVAL = 0.008

    def error(self, key):
        return BotError(t(key))

    def needs_admin(self):
        """Game chạy bằng quyền admin mà tool thì không: Windows sẽ chặn click / chụp màn hình của tool."""
        try:
            _, pid = win32process.GetWindowThreadProcessId(self.hwnd)
        except pywintypes.error:
            return False
        return process_elevated(pid) is True and not self_elevated()


def _red_minus_blue(im):
    return im[:, :, 2].astype(np.float32) - im[:, :, 0].astype(np.float32)


def find_resource_boxes(img, gold_icon, stone_icon, gold_rmb=None):
    """Vùng chứa số vàng / Skystone, tính từ vị trí icon trên thanh tài nguyên
    (thanh này căn lề phải nên dịch chuyển khi icon sự kiện xuất hiện / biến mất)."""
    x0, y0, x1, y1 = TOPBAR_REGION
    sg, (gx, _) = Vision.best(
        _red_minus_blue(img[y0:y1, x0:x1]),
        _red_minus_blue(gold_icon) if gold_rmb is None else gold_rmb,
        (0, 0, x1 - x0, y1 - y0),
    )
    gx += x0
    ss, (sx, _) = Vision.best(img, stone_icon, TOPBAR_REGION)
    if sg < 0.85 or ss < 0.75 or not 60 < sx - gx < 400:
        return None, None
    y0, y1 = RES_Y
    gold = (gx + 22, y0, sx - 5, y1)
    stone = (sx + 19, y0, min(BASE_W, sx + 19 + 119), y1)
    return gold, stone


class Vision:
    def __init__(self):
        def load(name):
            img = imread(os.path.join(ASSETS, name))
            if img is None:
                raise FileNotFoundError(t('err_assets_missing', name=name))
            return img

        self.items = {k: load(f'{k}.png') for k in ITEMS}
        self.coin = load('coin.png')
        self.res_gold = load('res_gold.png')
        self.res_stone = load('res_stone.png')
        self.shop_mark = load('screen_shop.png')
        self.buy_popup = load('popup_buy.png')
        self.refresh_popup = load('popup_refresh.png')
        self.conn_retry = load('conn_retry.png')
        self._shop_mark_mean = max(1.0, float(self.shop_mark.mean()))
        self._res_gold_rmb = _red_minus_blue(self.res_gold)
        self._coin_cache = (None, None)
        self.numbers = NumberReader(os.path.join(ASSETS, 'digits.npz'), os.path.join(ASSETS, 'glyphs.npz'))
        self.popup_items = {
            k: [cv2.resize(t, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
                for s in (0.96, 1.0, 1.04)]
            for k, t in self.items.items()
        }

    best = staticmethod(template_best)

    @staticmethod
    def find_all(img, tmpl, region, thr, limit=6):
        x0, y0, x1, y1 = region
        res = cv2.matchTemplate(img[y0:y1, x0:x1], tmpl, cv2.TM_CCOEFF_NORMED)
        th, tw = tmpl.shape[:2]
        hits = []
        while len(hits) < limit:
            _, mx, _, (lx, ly) = cv2.minMaxLoc(res)
            if mx < thr:
                break
            hits.append((float(mx), lx + x0, ly + y0))
            res[max(0, ly - th // 2):ly + th // 2 + 1, max(0, lx - tw // 2):lx + tw // 2 + 1] = -1
        return hits

    def _shop_mark(self, img):
        """(độ khớp, độ sáng tương đối) của nút Refresh góc dưới trái - dấu hiệu đang ở Secret Shop."""
        score, (x, y) = self.best(img, self.shop_mark, SHOP_MARK_REGION)
        th, tw = self.shop_mark.shape[:2]
        return score, img[y:y + th, x:x + tw].mean() / self._shop_mark_mean

    def is_shop(self, img):
        """Màn hình shop không bị popup nào che (popup làm tối nền, nên kiểm tra cả độ sáng)."""
        score, bright = self._shop_mark(img)
        return score >= SCREEN_THRESHOLD and bright > 0.7

    def is_shop_covered(self, img):
        """Màn hình shop bị phủ tối: game đang chờ server (vòng xoay), báo mất kết nối, hoặc có popup."""
        score, bright = self._shop_mark(img)
        return score >= SCREEN_THRESHOLD and bright <= 0.7

    def is_connection_error(self, img):
        """Dải xanh "There was a connection error. Please try to connect again." của game. Nhận theo hình dạng / màu
        (không theo chữ, nên không phụ thuộc ngôn ngữ game); popup Refresh / Buy cùng kiểu dải nhưng có nút."""
        if not connection_band(img):
            return False
        if (not connection_plain(img)
                and self.best(img, self.conn_retry, CONN_RETRY_REGION)[0] < CONN_RETRY_THRESHOLD):
            return False
        return not self.is_refresh_popup(img) and not self.is_buy_popup(img)

    def is_buy_popup(self, img):
        return self.best(img, self.buy_popup, BUY_POPUP_REGION)[0] >= SCREEN_THRESHOLD

    def is_refresh_popup(self, img):
        return self.best(img, self.refresh_popup, REFRESH_POPUP_REGION)[0] >= SCREEN_THRESHOLD

    def diagnose(self, img):
        """Chuỗi điểm nhận diện ngắn gọn cho dòng [diag] khi dừng vì lỗi."""
        shop_score, shop_bright = self._shop_mark(img)
        buy = self.best(img, self.buy_popup, BUY_POPUP_REGION)[0]
        ref = self.best(img, self.refresh_popup, REFRESH_POPUP_REGION)[0]
        conn = int(connection_band(img))
        return f'shop={shop_score:.2f}(b={shop_bright:.2f}) buy={buy:.2f} refresh={ref:.2f} conn={conn}'

    def find_item(self, img, key):
        """Danh sách (score, y_nút_Buy, còn_hàng) cho mọi dòng chứa vật phẩm `key`."""
        out = []
        for score, _, y in self.find_all(img, self.items[key], ICON_REGION, ITEM_THRESHOLD):
            by = y + BUY_BTN_DY
            if by + 12 >= BASE_H:
                continue
            out.append((score, by, self.buy_available(img, by)))
        return out

    @staticmethod
    def buy_available(img, by):
        x0, x1 = BUY_COLOR_X
        b, g, r = img[max(0, by - 8):by + 8, x0:x1].reshape(-1, 3).mean(0)
        return g - r > 10 and g - b > 12

    def _coins(self, img):
        if img is self._coin_cache[0]:
            return self._coin_cache[1]
        hits = self.find_all(img, self.coin, COIN_REGION, 0.7, limit=8)
        self._coin_cache = (img, hits)
        return hits

    def list_position(self, img):
        """'top' / 'bottom' / 'middle' dựa trên vị trí các icon đồng vàng ở cột giá."""
        ys = [y for _, _, y in self._coins(img)]

        def near(v):
            return any(abs(y - v) <= 6 for y in ys)

        if near(LIST_TOP_COIN_Y) and not near(LIST_TOP_COIN_Y + 55):
            return 'top'
        if near(LIST_BOTTOM_COIN_Y) and not near(LIST_BOTTOM_COIN_Y + 54):
            return 'bottom'
        return 'middle'

    def row_icons(self, img):
        """{y đồng vàng ở cột giá: ảnh xám ô icon vật phẩm của dòng đó} cho mọi dòng thấy trọn icon."""
        out = {}
        for _, _, y in self._coins(img):
            top = y + COIN_TO_BUY - BUY_BTN_DY
            if 0 <= top and top + ICON_SIZE <= BASE_H:
                out[y] = cv2.cvtColor(img[top:top + ICON_SIZE, ICON_X:ICON_X + ICON_SIZE],
                                      cv2.COLOR_BGR2GRAY).astype(np.int16)
        return out

    @staticmethod
    def icons_changed(old, new):
        """Danh sách đã đổi: ít nhất một dòng (cùng vị trí) có icon vật phẩm khác hẳn. So từng ô icon thay cho trung
        bình cả cột: hai danh sách liên tiếp có nhiều dòng giống nhau (Hero 29,000...) chỉ chênh trung bình ~5, sát ngưỡng
        (15/11: refresh xong mà tool tưởng chưa đổi, chờ hết giờ rồi báo lỗi); từng ô icon thì chênh >= 37, nhiễu <= 1."""
        diffs = [float(np.abs(icon - old[min(old, key=lambda z: abs(z - y))]).mean())
                 for y, icon in new.items() if old and min(abs(z - y) for z in old) <= 4]
        return bool(diffs) and max(diffs) > NEW_LIST_ICON_DIFF

    def popup_item_score(self, img, key):
        return max(self.best(img, t, POPUP_ICON_REGION)[0] for t in self.popup_items[key])

    def resource_boxes(self, img):
        return find_resource_boxes(img, self.res_gold, self.res_stone, self._res_gold_rmb)

    def read_resources(self, img, expect=(None, None)):
        """(vàng, Skystone). `expect`: số dự kiến của từng loại (xem NumberReader.read, tham số `accept`)."""
        gold_box, stone_box = self.resource_boxes(img)
        if gold_box is None:
            return None, None
        return self.numbers.read(img, gold_box, expect[0]), self.numbers.read(img, stone_box, expect[1])

    def read_resource(self, img, which, expected=None):
        """Dùng cùng vùng nhận diện và bộ đọc số cho tài nguyên đang kiểm tra."""
        box = self.resource_boxes(img)[which]
        return self.numbers.read(img, box, expected) if box is not None else None


@dataclass
class Loss:
    since: float
    tapped: float = 0.0
    seen: float = 0.0
    covered_since: float | None = None

    def tap(self):
        self.tapped = self.seen = self.covered_since = time.time()

    def look(self, covered):
        now = time.time()
        if covered:
            self.covered_since = self.covered_since or now
        elif self.covered_since is not None:
            self.seen += now - self.covered_since
            self.covered_since = None

    def is_over(self):
        return (self.covered_since or time.time()) - self.seen >= COVERED_WAIT


@dataclass
class Taps:
    count: int = 0
    refused: bool = False
    first: float | None = None
    offered_since: float | None = None
    missed_since: float | None = None
    settled: np.ndarray | None = None
    open_again: object = None


class Away:
    def __init__(self, after_confirm=False, started=None):
        self.after_confirm = after_confirm
        self.started = time.time() if started is None else started
        self.was_lost = False
        self.lost_since = None
        self.back()

    def back(self):
        self.kind = None
        self.since = None
        self.last = None
        lost_since, self.lost_since = self.lost_since, None
        if lost_since is not None:
            self.started += time.time() - max(self.started, lost_since)
        return lost_since is not None

    def is_over(self, kind):
        now = time.time()
        if kind != self.kind:
            self.kind, self.since = kind, now
        if self.lost_since is not None:
            return now - self.lost_since >= CONNECTION_WAIT
        limit = {'covered': COVERED_WAIT, 'still': STILL_WAIT, 'moving': UNKNOWN_WAIT}[kind]
        return now - self.since >= limit or now - self.started >= UNKNOWN_WAIT


@dataclass
class Limits:
    """Giới hạn của một lần chạy (0 = không giới hạn)."""
    max_covenant: int = 0
    max_mystic: int = 0
    max_friendship: int = 0
    max_refreshes: int = 0
    max_minutes: int = 0


@dataclass
class Stats:
    refreshes: int = 0
    skystone_spent: int = 0
    gold_spent: int = 0
    bought: dict = field(default_factory=lambda: {k: 0 for k in ITEMS})
    gold: int | None = None
    skystone: int | None = None
    number_errors: int = 0
    start: float = field(default_factory=time.time)
    status: str | None = None
    end: float | None = None
    paused_secs: float = 0.0
    pause_start: float | None = None
    _pause_lock: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)

    def begin_pause(self):
        with self._pause_lock:
            self.pause_start = time.time()

    def end_pause(self):
        with self._pause_lock:
            self.paused_secs += time.time() - self.pause_start
            self.pause_start = None

    def elapsed(self):
        with self._pause_lock:
            now = self.end or time.time()
            paused = self.paused_secs + (now - self.pause_start if self.pause_start else 0.0)
            return now - self.start - paused


def run_estimate(s: Stats, L: Limits):
    """(phần đã xong 0..1, số giây còn lại, tổng số refresh dự kiến); phần nào không biết thì None.
    Tính theo giới hạn sẽ chạm trước: Refresh tối đa, số Skystone hiện có hoặc Dừng sau (phút). Giới hạn thời gian
    dùng đúng đồng hồ của time_up() (s.elapsed(), không tính lúc tạm dừng): phần đã xong là phần lớn hơn giữa theo
    refresh và theo thời gian, số giây còn lại là số nhỏ hơn; chỉ có giới hạn thời gian thì tính theo thời gian
    (tổng số refresh vẫn None). Mua đủ vật phẩm thì không đoán trước được nên không tính. Android RunEstimate.of
    tính y hệt."""
    caps = []
    if L.max_refreshes:
        caps.append(L.max_refreshes)
    if s.skystone is not None:
        caps.append(s.refreshes + s.skystone // REFRESH_COST)
    total = max(min(caps), s.refreshes) if caps else None
    elapsed = s.elapsed()
    fraction = eta = None
    if total is not None:
        fraction = s.refreshes / total if total else 1.0
        if s.refreshes:
            eta = (total - s.refreshes) * elapsed / s.refreshes
    if L.max_minutes > 0:
        limit = 60 * L.max_minutes
        fraction = min(1.0, max(fraction or 0.0, elapsed / limit))
        left = max(0.0, limit - elapsed)
        eta = left if eta is None else min(eta, left)
    return fraction, eta, total


class ShopBot:
    loss = None
    unsettled_since = None

    def __init__(self, window: GameWindow, limits: Limits, targets: dict,
                 auto_restore=True, log=print, on_stats=None, on_finish=None, tap_delay=False, tap_offset=False,
                 diagnostics=True, wait_user=True, on_activity=None, on_crash=None):
        self.diagnostics = diagnostics
        self._diag_buf = DiagBuffer(RECENT_FRAMES, RECENT_EVERY)
        self._recent = self._diag_buf.recent
        self._run_id = datetime.now().strftime('%Y%m%d_%H%M%S')
        os.makedirs(LOGS, exist_ok=True)
        self.logfile = os.path.join(LOGS, f'run_{self._run_id}.log')
        self._diag_dir = None
        self._diag_count = 0
        self._diag_saved = collections.deque()
        self.win = window
        self.adb = getattr(window, 'via_adb', False)
        self._grab_secs = 0.0
        self._list_end = None
        self.limits = limits
        self.targets = [k for k, on in targets.items() if on]
        self.auto_restore = auto_restore
        self.wait_user = wait_user
        self.tap_delay = tap_delay
        self.tap_offset = tap_offset
        self.vision = Vision()
        self.stats = Stats()
        self._log = log
        self._on_stats = on_stats or (lambda s: None)
        self._on_finish = on_finish or (lambda reason: None)
        self._on_activity = on_activity
        self._on_crash = on_crash or (lambda error: None)
        self._stop = threading.Event()
        self._pause = threading.Event()
        self.thread = None
        self.failed = False
        self.expected = {0: None, 1: None}
        self._number_errors_logged = set()
        self._logfile = None
        self._cursor = None
        self._cursor_moved = 0.0
        self._cursor_seen = False
        self._slow_logged_at = 0.0

    def log(self, msg, level='info'):
        line = f'[{datetime.now():%H:%M:%S}] {msg}'
        self._log(line, level)
        if self._logfile:
            try:
                self._logfile.write(line + '\n')
                self._logfile.flush()
            except OSError:
                pass

    def trace(self, msg):
        """Chi tiết kỹ thuật chỉ ghi vào logs/run_*.log (không hiện trên giao diện)."""
        if getattr(self, '_logfile', None):
            try:
                self._logfile.write(f'[{datetime.now():%H:%M:%S}] (trace) {msg}\n')
                self._logfile.flush()
            except OSError:
                pass

    def _open_logfile(self):
        try:
            self._logfile = open(self.logfile, 'a', encoding='utf-8')
            self._logfile.write(f'window={self.win.content_width()}px diagnostics={self.diagnostics}'
                                + (f' methods={getattr(self.win, "methods", None)}' if getattr(self.win, 'methods', None) else '')
                                + '\n')
        except OSError:
            self._logfile = None
        for old in sorted(glob.glob(os.path.join(LOGS, 'diag', 'run_*')))[:-(DIAG_KEEP_RUNS - 1)]:
            shutil.rmtree(old, ignore_errors=True)

    @property
    def _recent_at(self):
        return self._diag_buf.last_at

    @_recent_at.setter
    def _recent_at(self, val):
        self._diag_buf.last_at = val

    def _remember(self, img):
        self._diag_buf.remember(img)

    def _diag_path(self, tag):
        if self._diag_dir is None:
            self._diag_dir = os.path.join(LOGS, 'diag', f'run_{self._run_id}')
            os.makedirs(self._diag_dir, exist_ok=True)
        self._diag_count += 1
        return os.path.join(self._diag_dir, f'{self._diag_count:04d}_{datetime.now():%H%M%S}_{tag}.jpg')

    def diag(self, img, tag):
        """Lưu khung hình (JPEG) quanh mỗi lần mua / refresh để người dùng gửi kèm khi báo lỗi (bài thử tắt bằng
        bot.diagnostics = False)."""
        if not getattr(self, 'diagnostics', False) or img is None:
            return
        try:
            path = self._diag_path(tag)
            imwrite_jpg(path, img)
            self._diag_saved.append(path)
            while len(self._diag_saved) > DIAG_MAX_IMAGES:
                os.remove(self._diag_saved.popleft())
        except OSError:
            pass

    def dump_recent(self, tag='error'):
        """Có lỗi: lưu ~15 giây khung hình ngay trước đó (luôn làm, kể cả khi bot.diagnostics = False)."""
        frames = list(self._recent)
        if not frames:
            return
        try:
            last = frames[-1][0]
            for ts, buf in frames:
                buf.tofile(self._diag_path(f'{tag}_{ts - last:+.2f}s'))
            self.trace(f'saved the last {len(frames)} frames before the error to {self._diag_dir}')
        except OSError:
            pass

    def stop(self):
        self._stop.set()

    def pause(self):
        """Tạm dừng ở điểm an toàn kế tiếp (đầu một vòng quét / ngay trước khi refresh), không bao giờ giữa lúc mua."""
        self._pause.set()

    def resume(self):
        self._pause.clear()

    @property
    def pause_requested(self):
        return self._pause.is_set()

    def pause_point(self):
        """Nếu người dùng đã bấm Tạm dừng: chờ tới khi bấm Chạy tiếp (hoặc Dừng). Thời gian tạm dừng không tính vào
        thời gian chạy. Chạy tiếp thì kiểm tra lại màn hình shop và đọc lại vàng / Skystone (người dùng có thể đã dùng
        game). Trả về True nếu đã tạm dừng."""
        if not self._pause.is_set() or self.stopping:
            return False
        S = self.stats
        S.status = 'paused'
        S.begin_pause()
        self._list_end = None
        self.log(t('log_paused'), 'warn')
        self.emit()
        while self._pause.is_set() and not self.stopping:
            time.sleep(0.1)
        S.end_pause()
        S.status = None
        self.emit()
        if self.stopping:
            return True
        self.log(t('log_resumed'))
        self.unsettled_since = None
        self.ensure_shop()
        self.expected = {0: None, 1: None}
        self.baseline(0)
        self.baseline(1)
        self.emit()
        return True

    @property
    def stopping(self):
        return self._stop.is_set()

    def sleep(self, t):
        self._stop.wait(t)

    def nap(self, interval):
        """Nghỉ giữa hai lần chụp màn hình. Giả lập (ADB): lần chụp vừa rồi (screencap ~0,2 giây) đã là quãng chờ, chỉ
        nghỉ phần `interval` còn thiếu; cửa sổ Steam: nghỉ đủ `interval`."""
        if getattr(self, 'adb', False):
            interval -= self._grab_secs
            if interval <= 0:
                return
        time.sleep(interval)

    def grab(self, timeout=15.0):
        """Chụp màn hình. Cửa sổ bị thu nhỏ / tràn ra ngoài màn hình / quá nhỏ thì tạm dừng chờ
        (tối đa WAIT_USER_TIMEOUT giây, bấm Dừng để thoát ngay)."""
        deadline = time.time() + timeout
        warned = None
        restored = False
        while True:
            if not self.win.alive():
                raise BotError(t('err_game_closed'))
            self.watch_pointer()
            problem = None
            start = time.perf_counter()
            img = self.win.capture()
            self._grab_secs = time.perf_counter() - start
            dt_ms = self._grab_secs * 1000.0
            if dt_ms > 500.0:
                now = time.monotonic()
                if now - self._slow_logged_at >= 5.0:
                    self._slow_logged_at = now
                    self.trace(f'[slow] capture={dt_ms:.0f}ms')
            if img is not None:
                width = self.win.content_width()
                if width >= MIN_CONTENT_W:
                    if warned:
                        self.log(t('log_capture_back'))
                        self.unsettled_since = None
                        self.stats.status = None
                        self.emit()
                    self._remember(img)
                    return img
            if img is not None and width and not self.win.minimized():
                problem = (t('wait_small', width=width, min=MIN_CONTENT_W), t('err_small', width=width), 'wait_small',
                           width)
            elif self.win.minimized():
                if self.auto_restore:
                    self.win.restore_no_focus()
                    if not restored:
                        self.log(t('log_restored'), 'warn')
                        restored = True
                else:
                    problem = (t('wait_minimized'), t('err_minimized'), 'wait_minimized', None)
            elif self.win.offscreen():
                problem = (t('wait_offscreen'), t('err_offscreen'), 'wait_offscreen', None)
            if problem and problem != warned:
                if not self.wait_user:
                    raise WindowProblem(problem[1], problem[2], problem[3])
                self.log(problem[0], 'warn')
                warned = problem
                deadline = time.time() + WAIT_USER_TIMEOUT
                self.stats.status = problem[2]
                self.emit()
            if self.stopping and warned:
                self.log(t('err_stopped_waiting'), 'warn')
                raise StopRequested()
            if time.time() > deadline:
                raise BotError(warned[1] if warned else t('err_no_capture'))
            self._list_end = None
            time.sleep(0.3)

    def watch_pointer(self):
        """Ghi nhận chuột thật có đang di chuyển trên cửa sổ game không (gọi mỗi lần chụp màn hình)."""
        probe = getattr(self.win, 'cursor_on_game', None)
        pos = probe() if probe else None
        if not self._cursor_seen:
            self._cursor_seen = True
            self._cursor = pos
        elif pos != self._cursor:
            self._cursor = pos
            self._cursor_moved = time.time()
            self._list_end = None

    def pointer_watched(self):
        """Bot có thấy chuột thật trên game không (watch_pointer). Giả lập chưa tìm ra cửa sổ (hwnd 0): không thấy."""
        return getattr(self.win, 'cursor_on_game', None) is not None and getattr(self.win, 'hwnd', None) != 0

    def pointer_busy(self):
        return self._cursor is not None and time.time() - self._cursor_moved < POINTER_STILL

    def wait_pointer(self):
        """Chuột thật đang di chuyển trên cửa sổ game thì chưa gửi thao tác: chờ chuột đứng yên POINTER_STILL giây
        hoặc rời khỏi game. Di chuyển liên tục quá POINTER_TIMEOUT giây thì dừng (người dùng đang dùng game).
        Trả về True nếu đã phải chờ (người dùng có thể đã thao tác trong game: màn hình cần kiểm tra lại)."""
        self.watch_pointer()
        if not self.pointer_busy():
            return False
        self.stats.status = 'pointer'
        self.log(t('wait_pointer'), 'warn')
        self.emit()
        since = time.time()
        try:
            while self.pointer_busy():
                if self.stopping:
                    raise StopRequested()
                if time.time() - since > POINTER_TIMEOUT:
                    raise BotError(t('err_pointer', secs=POINTER_TIMEOUT))
                time.sleep(0.05)
                self.watch_pointer()
        finally:
            self.stats.status = None
            self.emit()
        self.log(t('log_pointer_back'))
        self.unsettled_since = None
        return True

    def _jitter(self, bx, by, spread):
        return bx + random.uniform(-spread[0], spread[0]), by + random.uniform(-spread[1], spread[1])

    def _tap_point(self, bx, by):
        """Điểm bấm ngẫu nhiên đều trong ô TAP_BOX quanh tâm nút (xem BUTTON_BOXES / BUY_ROW_BOX)."""
        if (bx, by) == CONNECTION_TAP:
            return self._jitter(bx, by, TAP_OFFSET_WIDE)
        if (bx, by) in BUTTON_BOXES:
            cx, cy, w, h = BUTTON_BOXES[(bx, by)]
        else:
            cx, dy, w, h = BUY_ROW_BOX
            cy = by + dy
        x, y = self._jitter(cx, cy, (w * TAP_BOX / 2, h * TAP_BOX / 2))
        return x, max(y, LIST_TOP_Y)

    def ready(self, check):
        """Ngay trước một thao tác: chờ chuột thật (nếu đang di chuyển trên game), rồi chụp màn hình (chờ nếu cửa sổ
        đang thu nhỏ / tràn màn hình / quá nhỏ). Nếu đã phải chờ chuột thì màn hình phải vẫn đúng như lúc bot kiểm
        tra (`check(ảnh)`), không thì chờ nó trở lại (wait_back): người dùng có thể đã đóng popup / mở màn hình khác
        trong lúc chờ.
        Giả lập (ADB) không thu nhỏ / tràn màn hình được: không phải chờ chuột thì bấm luôn, không chụp."""
        paused = self.wait_pointer()
        if self.adb and not paused:
            return
        img = self.grab()
        if paused and check is not None:
            self.wait_back(img, check, True)

    def click(self, bx, by, check=None, before_tap=None):
        """`check(ảnh)`: xem ready(). `before_tap()`: xét ngay trước khi bấm, sau lúc nghỉ TAP_DELAY và ready() (người
        dùng có thể đã bấm Dừng trong lúc đó); trả về False thì không bấm. Trả về True nếu đã bấm, False nếu không."""
        if self.tap_delay:
            time.sleep(random.uniform(*TAP_DELAY))
        self.ready(check)
        if self.tap_offset:
            bx, by = self._tap_point(bx, by)
        if before_tap is not None and not before_tap():
            return False
        if self.tap_delay:
            self.win.click(bx, by, hold=random.uniform(*TAP_HOLD))
        else:
            self.win.click(bx, by)
        return True

    def wheel(self, bx, by, notches):
        self.ready(self.vision.is_shop)
        if self.tap_offset:
            bx, by = self._jitter(bx, by, SCROLL_OFFSET)
        self.win.wheel(bx, by, notches)

    def drag(self, bx, by0, by1):
        self.ready(self.vision.is_shop)
        if self.tap_offset:
            bx = self._jitter(bx, 0, SCROLL_OFFSET)[0]
        self.win.drag(bx, by0, by1)

    def _small(self, img):
        """Ảnh xám của cột icon + cột giá/nút Buy (xem MOTION_COLUMNS) để so chuyển động."""
        y0, y1 = MOTION_Y
        gray = cv2.cvtColor(img[y0:y1], cv2.COLOR_BGR2GRAY)
        return np.hstack([gray[:, x0:x1] for x0, x1 in MOTION_COLUMNS]).astype(np.int16)

    def wait_stable(self, timeout=LIST_WAIT, interval=0.05):
        """Chờ tới khi danh sách ngừng chuyển động."""
        prev = None
        calm = 0
        img = self.grab()
        deadline = time.time() + timeout
        while time.time() < deadline:
            small = self._small(img)
            if prev is not None and np.abs(small - prev).mean() < STILL_DIFF:
                calm += 1
                if calm >= 2:
                    return img
            else:
                calm = 0
            prev = small
            self.nap(interval)
            img = self.grab()
        return img

    def wait_for(self, cond, timeout, interval=0.05):
        deadline = time.time() + timeout
        while True:
            img = self.grab()
            if cond(img):
                return img
            if time.time() > deadline:
                return None
            self.nap(interval)

    def save_debug(self, img, tag):
        os.makedirs(LOGS, exist_ok=True)
        path = os.path.join(LOGS, f'{tag}_{datetime.now():%Y%m%d_%H%M%S}.png')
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

    def emit(self):
        self._on_stats(self.stats)

    def _set_resource(self, which, value):
        if which == 0:
            self.stats.gold = value
        else:
            self.stats.skystone = value

    def read_steady(self, which, img=None, timeout=READ_WAIT):
        """Đọc vàng (which=0) / Skystone (which=1): chỉ nhận khi 3 khung hình liên tiếp cho cùng kết quả.
        `img`: khung vừa chụp (nếu có) được dùng làm khung đầu tiên.
        Hết `timeout` mà không thấy icon vàng / Skystone trên thanh trên (banner thông báo đang che) thì chờ thêm tối đa
        BANNER_WAIT giây, một lần mỗi lượt gọi. Thấy icon mà số không đọc được / không đứng yên thì không chờ thêm.
        Shop bị che: chờ shop trở lại (wait_back). Bấm Dừng trong lúc đọc: dừng ngay (StopRequested), như Android
        ShopBot.readSteady."""
        vals = []
        deadline = time.time() + timeout
        banner_extended = False
        try:
            while True:
                if self.stopping:
                    raise StopRequested()
                if img is None:
                    img = self.grab()
                last, img = img, None
                self.need_shop(last)
                vals = (vals + [self.vision.read_resource(last, which)])[-3:]
                if len(vals) == 3 and vals[0] is not None and vals.count(vals[0]) == 3:
                    return vals[0]
                if time.time() >= deadline:
                    if not banner_extended and self.vision.resource_boxes(last)[0] is None:
                        banner_extended = True
                        deadline = time.time() + BANNER_WAIT
                        self.stats.status = 'wait_banner'
                        self.log(t('wait_banner'), 'warn')
                        self.emit()
                    else:
                        break
                if banner_extended:
                    self.nap(0.25)
        finally:
            if banner_extended:
                self.stats.status = None
                self.emit()
        return None

    def number_error(self, which, seen, expected, img=None):
        """Số vàng (which=0) / Skystone (which=1) không đọc được (`seen` None) hoặc khác số tool tự tính: không dừng, đếm
        vào stats.number_errors (app mời báo lỗi khi chạy xong). Mỗi loại lỗi chỉ ghi nhật ký và lưu ảnh một lần mỗi lượt,
        các lần sau chỉ ghi vào file log."""
        self.stats.number_errors += 1
        name = t('gold') if which == 0 else 'Skystone'
        self.trace(f'{NUMBER_ERROR} which={which} seen={seen} expected={expected}')
        kind = (which, seen is None)
        if kind in self._number_errors_logged:
            return
        self._number_errors_logged.add(kind)
        self.save_debug(self.grab() if img is None else img, 'number_unread' if seen is None else 'number_differs')
        if seen is not None:
            self.log(t('log_number_differs', name=name, seen=_fmt(seen), number=_fmt(expected)), 'error')
        elif expected is not None:
            self.log(t('log_number_unread', name=name, number=_fmt(expected)), 'error')
        else:
            self.log(t('log_number_unknown', name=name), 'error')

    def baseline(self, which, img=None):
        """Đọc mới giá trị hiện tại ngay trước một thao tác và cập nhật thống kê.
        Không đọc được, hoặc thấp hơn mức dự kiến sau thao tác trước: báo number_error rồi dùng mức dự kiến (nếu có),
        không bao giờ dùng số cũ. Số đó đã từng không đọc được trong lượt này thì chỉ chờ READ_WAIT_AGAIN."""
        val = self.read_steady(which, img, READ_WAIT_AGAIN if (which, True) in self._number_errors_logged else READ_WAIT)
        exp = self.expected[which]
        if val is None or (exp is not None and val < exp):
            self.number_error(which, val, exp)
            val = exp
        self._set_resource(which, val)
        return val

    def wait_result(self, which, expected, settled_ok, timeout=SERVER_TIMEOUT, before=None, first_frame=None, away=None,
                    open_again=None, proven=None):
        """Chờ server trả kết quả sau khi xác nhận mua / refresh.
        Trạng thái 'đã ổn định' = màn hình shop + không còn chuyển động + settled_ok(ảnh) đúng
        (danh sách đã đổi / dòng đã bán). Khi đã ổn định:
          'ok'       : số đọc được == expected trên 3 khung liên tiếp (bỏ qua số trung gian của
                       hiệu ứng đếm); hoặc không biết expected và đã ổn định 3 khung liên tiếp.
          'mismatch' : số đọc được ổn định nhưng khác expected suốt MISMATCH_AFTER giây. Số trong khoảng (expected, before]
                       (`before`: số trước thao tác) thì không tính: server chưa trừ, hoặc game đang đếm dần
                       về số mới (có lúc dừng ở một số trung gian vài khung hình) -> chờ tiếp tới hết giờ.
          'unread'   : ổn định UNREAD_AFTER giây mà không đọc được số nào.
        Màn hình shop bị phủ tối / game báo mất kết nối -> chờ như keep_waiting (không bấm lại Refresh / Buy); shop hiện
        lại thì có đủ `timeout` giây để thấy kết quả, nhưng cả lượt chờ không quá UNKNOWN_WAIT giây kể từ lần bấm Confirm
        đầu (`away`), trừ lúc mất kết nối.
        `open_again(ảnh)`: đúng popup vừa bấm Confirm lại hiện rõ -> 'popup' (game đã bỏ qua lần bấm).
        `proven(ảnh)`: bằng chứng đủ chắc để nhận kết quả khi số không khớp `expected` (mặc định: settled_ok là đủ).
        Hết giờ khi shop vẫn đang ổn định (đã thấy dòng đã bán / danh sách mới) -> 'mismatch' / 'unread': chỉ con số là sai.
        Hết giờ mà chưa thấy -> 'timeout' ('connection' nếu game đã báo mất kết nối). Trả về (trạng_thái, ảnh, giá_trị).
        `first_frame`: ảnh vừa thấy popup đóng, dùng làm khung đầu tiên để so chuyển động."""
        prev = None
        vals = []
        last = None
        since = None
        read_any = False
        away = away or Away(after_confirm=True)
        deadline = time.time() + timeout
        img = None
        while time.time() < deadline and (away.lost_since is not None or time.time() - away.started < UNKNOWN_WAIT):
            img = self.grab() if first_frame is None else first_frame
            first_frame = None
            small = self._small(img)
            calm = prev is not None and np.abs(small - prev).mean() < STILL_DIFF
            prev = small
            in_shop = (calm or away.lost_since is not None) and self.vision.is_shop(img)
            if in_shop:
                self.game_in_sight(away)
            if not (calm and in_shop and settled_ok(img)):
                vals, since, read_any = [], None, False
                if not in_shop and open_again is not None and open_again(img):
                    return 'popup', img, None
                if in_shop or not self.vision.is_shop_covered(img):
                    away.kind = None
                    self.looked(False)
                elif self.keep_waiting(away, img):
                    deadline = time.time() + timeout
                else:
                    break
                self.nap(0.05)
                continue
            now = time.time()
            sure = proven is None or proven(img)
            since = (since or now) if sure else None
            val = self.vision.read_resource(img, which, expected)
            if val is not None:
                last = val
                read_any = True
            vals = (vals + [val])[-3:]
            full = len(vals) == 3
            if expected is None:
                if full and sure:
                    steady = vals[0] if vals[0] is not None and vals.count(vals[0]) == 3 else None
                    return 'ok', img, steady
            else:
                if full and all(v == expected for v in vals):
                    return 'ok', img, expected
                steady = vals[0] if full and vals[0] is not None and vals.count(vals[0]) == 3 else None
                pending = steady is not None and before is not None and expected < steady <= before
                if sure and steady is not None and not pending and now - since > MISMATCH_AFTER:
                    return 'mismatch', img, steady
            if sure and not read_any and now - since > UNREAD_AFTER:
                return 'unread', img, None
            self.nap(0.05)
        if since is not None and time.time() - since > MISMATCH_AFTER:
            return ('ok' if last == expected else 'unread' if last is None else 'mismatch'), img, last
        return 'connection' if away.was_lost else 'timeout', img, last

    def time_up(self):
        return self.limits.max_minutes > 0 and self.stats.elapsed() >= 60 * self.limits.max_minutes

    def check_time_limit(self):
        if self.time_up():
            raise ShopTimeUp()

    def limit_before_refresh(self):
        L, S = self.limits, self.stats
        if L.max_refreshes and S.refreshes >= L.max_refreshes:
            return t('stop_max_refreshes', n=L.max_refreshes)
        if S.skystone is not None and S.skystone < REFRESH_COST:
            return t('stop_sky_short')
        caps = {'covenant': L.max_covenant, 'mystic': L.max_mystic, 'friendship': L.max_friendship}
        if self.targets and all(caps[k] and S.bought[k] >= caps[k] for k in self.targets):
            return t('stop_all_bought')
        return None

    def can_buy(self, key):
        """(được_mua, lý_do_dừng)."""
        L, S = self.limits, self.stats
        name = ITEMS[key]['name']
        price = ITEMS[key]['price']
        cap = {'covenant': L.max_covenant, 'mystic': L.max_mystic, 'friendship': L.max_friendship}[key]
        if cap and S.bought[key] >= cap:
            return False, None
        if S.gold is not None and S.gold < price:
            return False, t('buy_gold_short', name=name)
        return True, None

    def ensure_shop(self, timeout=OPEN_SHOP_WAIT):
        img = self.wait_for(self.vision.is_shop, timeout=timeout, interval=0.25)
        if img is None:
            path = self.save_debug(self.grab(), 'not_shop')
            raise BotError(t('err_not_shop', path=path))
        return img

    def need_shop(self, img):
        self.wait_back(img, self.vision.is_shop, False)

    def wait_back(self, img, wanted, before_tap):
        if wanted(img):
            self.looked(False)
            return
        self._list_end = None
        self.diag(img, 'away')
        self.unsettled_since = self.unsettled_since or time.time()
        away = Away(started=self.unsettled_since)

        def away_too_long():
            path = self.save_debug(img, 'away_too_long')
            if away.was_lost:
                return BotError(t('err_connection', detail=path))
            return BotError(t('err_screen_changed' if before_tap else 'err_not_shop', path=path))
        while not self.vision.is_shop(img):
            if self.stopping:
                raise StopRequested()
            if not self.keep_waiting(away, img):
                raise away_too_long()
            self.nap(0.05)
            img = self.grab()
            if wanted(img):
                break
        self.game_in_sight(away)
        if self.vision.is_shop(img):
            if self.unsettled_since is not None and time.time() - self.unsettled_since >= UNKNOWN_WAIT:
                raise away_too_long()
            self.expected = {0: None, 1: None}
            raise ShopWasAway()

    def again_when_back(self, action, *args):
        while True:
            try:
                return action(*args)
            except ShopWasAway:
                pass

    def looked(self, covered):
        if self.loss is not None:
            self.loss.look(covered)

    def game_in_sight(self, away):
        self.looked(False)
        if away.back():
            self.unsettled_since = None
            self.log(t('log_reconnected'))

    def answer_connection_message(self, away, img):
        now, loss = time.time(), self.loss
        if loss is not None and away.lost_since is None and loss.is_over():
            loss = None

        def still_there():
            return self.vision.is_connection_error(self.grab())
        if loss is not None and now - loss.since >= CONNECTION_WAIT:
            if not still_there():
                return
        else:
            if loss is not None and now - loss.tapped < CONNECTION_TAP_EVERY:
                return
            if self.click(*CONNECTION_TAP, before_tap=still_there) is False:
                return
            loss = loss or Loss(time.time())
            loss.tap()
        if away.lost_since is None:
            self._list_end = None
            self.log(t('log_connection_lost' if away.after_confirm else 'log_connection_lost_btn'), 'warn')
            self.diag(img, 'connection_error')
        self.loss = loss
        away.was_lost = True
        away.lost_since = loss.since

    def keep_waiting(self, away, img):
        covered = self.vision.is_shop_covered(img)
        self.looked(covered)
        if covered and self.vision.is_connection_error(img):
            self.answer_connection_message(away, img)
        if covered:
            kind = 'covered'
        else:
            small = self._small(img)
            moved = away.last is not None and np.abs(small - away.last).mean() >= STILL_DIFF
            away.last = small
            kind = 'moving' if moved else 'still'
        return not away.is_over(kind)

    def tap_until(self, point, done, offered, same, check, step, before_tap=None, away=None, taps=None, img=None):
        away, taps = away or Away(), taps or Taps()
        if not taps.count:
            if self.click(*point, check=check, before_tap=before_tap) is False:
                return None, False
            taps.count = 1
            taps.first = taps.offered_since = away.started = time.time()
        at_least = SERVER_TIMEOUT if step == 'confirm' else TAPS * ANSWER_WAIT

        def unanswered():
            nonlocal img
            img = self.grab()
            if done(img) or not offered(img):
                return False
            taps.refused = not same(img) or step != 'cancel' and not self.may_go_on()
            return not taps.refused
        while True:
            if img is None:
                img = self.grab()
            closed = done(img)
            looked = time.time()
            seen = closed or offered(img)
            looked = time.time() - looked
            now = time.time()
            if seen:
                self.game_in_sight(away)
                if closed:
                    taps.missed_since = taps.missed_since or now
                    return img, False
                if taps.missed_since is not None and now - taps.missed_since >= BUTTON_GONE:
                    taps.offered_since = now
                taps.missed_since = None
                if now - taps.offered_since >= ANSWER_WAIT:
                    if taps.count < TAPS and not (taps.refused and step == 'confirm'):
                        taps.refused = False
                        if self.click(*point, before_tap=unanswered) is not False:
                            taps.count += 1
                            taps.offered_since = time.time()
                            img = None
                            continue
                        if not taps.refused:
                            continue
                    give_up = taps.refused and step == 'open' and (away.was_lost or not self.may_go_on())
                    if give_up or now - taps.first >= at_least:
                        if step == 'open' and away.was_lost:
                            raise ShopWasAway()
                        return None, False
            else:
                taps.missed_since = taps.missed_since or now
                if self.stopping and step == 'open':
                    raise StopRequested()
                if self.stopping and step == 'cancel' and now - taps.missed_since >= BUTTON_GONE:
                    return None, False
                if not self.keep_waiting(away, img):
                    return None, away.was_lost
            self.nap(max(0.0, 0.05 - looked))
            img = None

    def may_go_on(self):
        return not self.stopping and not self.time_up()

    def leave_if_asked(self):
        if self.stopping:
            raise StopRequested()
        self.check_time_limit()

    def click_until(self, point, cond, same=lambda img: True):
        img, lost_too_long = self.tap_until(point, cond, self.vision.is_shop, same, self.vision.is_shop, 'open')
        if lost_too_long:
            self.leave_if_asked()
            raise BotError(t('err_connection', detail=self.save_debug(self.grab(), 'away_too_long')))
        return img

    def wait_settled(self, point, timeout=SETTLE_WAIT, interval=0.04, first_frame=None):
        """Chờ vùng quanh nút `point` hết animation, có thể bắt đầu bằng ảnh vừa thấy popup. Trả về ảnh cuối cùng."""
        region = self._button_area(point)
        prev = img = None
        calm = 0
        deadline = time.time() + timeout
        while time.time() < deadline:
            img = self.grab() if first_frame is None else first_frame
            first_frame = None
            cur = img[region].astype(np.int16)
            if prev is not None and np.abs(cur - prev).mean() < 1.0:
                calm += 1
                if calm >= 3:
                    return img
            else:
                calm = 0
            prev = cur
            self.nap(interval)
        return img

    @staticmethod
    def _button_area(point):
        x, y = point
        return slice(max(0, y - 22), y + 22), slice(max(0, x - 75), x + 75)

    def _button_diff(self, img, other, point):
        area = self._button_area(point)
        return float(cv2.absdiff(img[area], other[area]).mean())

    @staticmethod
    def _same_balance(img, other):
        x0, y0, x1, y1 = BALANCE_REGION
        return int(cv2.absdiff(img[y0:y1, x0:x1], other[y0:y1, x0:x1]).max()) <= BALANCE_DIFF

    def close_popup(self, confirm_point, is_popup, check=None, before_tap=None, first_frame=None, spends=False, away=None,
                    taps=None):
        """Bấm nút của popup tới khi popup đóng (tap_until).
        Trả về (trạng thái, ảnh popup vừa đóng). Trạng thái là True nếu đã đóng, False nếu vẫn mở, None nếu chưa bấm,
        'lost' nếu đã bấm Confirm mà game mất kết nối quá CONNECTION_WAIT.
        `check(ảnh)`: điều kiện popup phải còn đúng sau khi chờ chuột thật và trước mỗi lần bấm lại (mặc định is_popup).
        `before_tap()`: chỉ xét trước lần bấm đầu: sau khi nút đã đứng yên, rồi xét lại ngay trước khi bấm (trong
        click(), sau lúc nghỉ TAP_DELAY / chờ chuột). Trả về False thì dừng, chưa bấm gì.
        `spends`: nút Confirm. Chỉ bấm lại khi vàng / Skystone trên thanh trên chưa đổi, chưa bấm Dừng, chưa hết giờ.
        Nút Cancel: đã bấm Dừng mà nút không còn hiện rõ thì không chờ tiếp.
        `taps`: các lần bấm của popup này. Popup hiện lại trong lúc chờ kết quả (wait_result) thì gọi lại với `taps` cũ và
        `first_frame` là ảnh popup đó: chờ tiếp với số lần bấm và mốc giờ đã có."""
        taps = taps or Taps()
        if not taps.count:
            taps.settled = self.wait_settled(confirm_point, first_frame=first_frame)
            first_frame = None
            if before_tap is not None and not before_tap():
                return None, None
        settled = taps.settled
        check = check or is_popup

        lost = self.vision.is_connection_error

        def closed(im):
            return not is_popup(im) and not lost(im)

        def offered(im):
            return (settled is None or self._button_diff(im, settled, confirm_point) <= BUTTON_DIFF) and not lost(im)

        def same(im):
            return settled is not None and check(im) and (not spends or self._same_balance(im, settled))
        taps.open_again = lambda im: offered(im) and is_popup(im)
        try:
            img, lost_too_long = self.tap_until(confirm_point, closed, offered, same, check, 'confirm' if spends else 'cancel',
                                                before_tap=before_tap, away=away, taps=taps, img=first_frame)
        except ShopWasAway:
            if spends:
                raise
            return True, None
        if spends and lost_too_long:
            return 'lost', None
        return (None if not taps.count else img is not None), img

    def scroll_list(self, to_top, on_arrive=None, img=None):
        """Cuộn danh sách lên đầu / xuống cuối.
        Các dòng cách nhau ~109px nhưng quãng cuộn là ~162px, nên vị trí icon đồng vàng có thể trông
        như 'cuối' khi mới cuộn được nửa dòng. Vì vậy luôn xác nhận bằng cách cuộn thêm: tới tận cùng
        thì danh sách không nhúc nhích nữa.
        Giả lập (ADB): không vuốt xác nhận. Một lần vuốt (tối đa ~300px) dài
        hơn cả quãng cuộn (~162px), nên ngay sau lần vuốt về phía đích danh sách nằm đúng ở tận cùng; refresh xong thì
        game đưa danh sách mới về đầu (self._list_end). Chưa chắc (bắt đầu chạy, sau tạm dừng, người dùng có thể đã
        cuộn, không có `img`) thì vẫn vuốt một lần dù list_position đã báo tới nơi: danh sách lệch đúng một dòng cũng
        trông như đầu / cuối, quét luôn là sót một dòng. Bot đã tự vuốt về phía đích trong lần gọi này thì tin lần vuốt
        đó dù sau đó chuột thật có di chuyển (không thì chuột cứ chốc chốc lại di chuyển là vuốt mãi tới khi báo lỗi không
        cuộn được). Quét xong (`on_arrive`) mà danh sách không còn ở đích (bị cuộn đi trong lúc bot mua) thì vuốt lại rồi
        quét lại.
        `on_arrive(ảnh) -> ảnh mới`: gọi ngay khi danh sách có vẻ đã tới đích, trước khi cuộn xác nhận
        (để mua ngay, không phải chờ bước xác nhận).
        `img`: ảnh màn hình đã đứng yên từ bước trước (nếu có), khỏi phải chờ lại."""
        want = 'top' if to_top else 'bottom'
        notches = 6 if to_top else -6
        if img is None:
            self._list_end = None
            img = self.wait_stable()
        swiped = False
        for attempt in range(SCROLL_TRIES):
            self.need_shop(img)
            seen = self.vision.list_position(img)
            if seen == want and (not self.adb or swiped or self._list_end == want):
                if on_arrive:
                    img = on_arrive(img)
                if self.adb:
                    if self.stopping or self.vision.list_position(img) == want:
                        return img
                    self._list_end, swiped = None, False
                    continue
                ref = self._small(img)
                self.wheel(*LIST_POINT, 3 if to_top else -3)
                self.sleep(SCROLL_SETTLE)
                nxt = self.wait_stable()
                if np.abs(self._small(nxt) - ref).mean() < STILL_DIFF and self.vision.list_position(nxt) == want:
                    return nxt
                img = nxt
                continue
            if self.adb:
                self.trace(f'swipe to the {want} (list looked: {seen})')
            if attempt < 4:
                self.wheel(*LIST_POINT, notches)
            else:
                self.drag(LIST_POINT[0], *((149, 477) if to_top else (477, 149)))
            if self.adb:
                self._list_end, swiped = want, True
            else:
                self.sleep(SCROLL_SETTLE)
            img = self.wait_stable()
        path = self.save_debug(img, f'scroll_{want}_failed')
        raise BotError(t('err_scroll_top' if to_top else 'err_scroll_bottom', path=path))

    def scan_and_buy(self, img, list_end):
        """Mua mọi mục tiêu còn hàng trên màn hình hiện tại.
        Món nào vướng giới hạn thì bỏ qua món đó (vẫn mua món khác), lý do được trả về để dừng
        sau khi quét xong. Trả về (ảnh mới nhất, lý do dừng hoặc None)."""
        blocked = set()
        bought_rows = []
        stop = None
        for _ in range(6):
            if self.stopping:
                return img, stop
            self.need_shop(img)
            todo = None
            for key in self.targets:
                if key in blocked:
                    continue
                hits, img = self.available_rows(img, key, bought_rows)
                if not hits:
                    continue
                self.baseline(0, img)
                ok, reason = self.can_buy(key)
                if not ok:
                    blocked.add(key)
                    if reason:
                        self.log(t('log_skip', name=ITEMS[key]['name'], reason=reason), 'warn')
                        stop = stop or reason
                    continue
                todo = (key, hits[0][1], hits[0][0])
                break
            if not todo:
                cb = getattr(self, '_on_activity', None)
                if cb:
                    try:
                        cb('emulator' if self.adb else 'steam')
                    except Exception:
                        pass
                return img, stop
            before = img
            self.diag(img, f'buy_{todo[0]}_decision')
            img = self.buy(*todo, list_end)
            bought_rows.append(todo[1])
            img = self.wait_restored(before, img, todo[1], bought_rows)
        return img, stop

    def row_states(self, img):
        """{y nút Buy: còn hàng?} của mọi dòng nhìn thấy (tìm dòng theo icon đồng vàng ở cột giá)."""
        out = {}
        for _, _, y in self.vision.find_all(img, self.vision.coin, COIN_REGION, 0.7, limit=8):
            by = y + COIN_TO_BUY
            if by + 12 < BASE_H:
                out[by] = self.vision.buy_available(img, by)
        return out

    def available_rows(self, img, key, bought_rows=()):
        """([(score, y nút Buy)] các dòng `key` còn hàng, ảnh mới nhất). Dòng trông như đã bán mà không phải dòng tool vừa
        mua thì xem lại trên ảnh mới trong SOLD_RECHECK giây: một khung hình đơn lẻ có thể chụp đúng lúc nút Buy đang
        mờ / bị che, bỏ qua là mất món."""
        hits = self.vision.find_item(img, key)
        rows = [(s, by) for s, by, ok in hits if ok]
        doubtful = [by for _, by, ok in hits if not ok and all(abs(by - b) > 8 for b in bought_rows)]
        if rows or not doubtful:
            return rows, img
        deadline = time.time() + SOLD_RECHECK
        while time.time() < deadline and not self.stopping:
            self.nap(0.05)
            img = self.grab()
            rows = [(s, by) for s, by, ok in self.vision.find_item(img, key) if ok]
            if rows:
                self.trace(f'{key}: Buy at y={doubtful} looked sold, available again on a newer frame')
                self.diag(img, f'{key}_available_again')
                return rows, img
        self.need_shop(img)
        return [], img

    def wait_restored(self, before, img, by, bought=(), timeout=None):
        """Sau khi mua: chờ các dòng khác trở lại đúng như trước khi mua (nút Buy cùng trạng thái, icon vật phẩm không bị
        che) rồi mới quét tiếp. Hiệu ứng sau khi mua (nút mờ dần / sáng dần, thông báo nhận vật phẩm) có thể làm một món
        còn hàng trông như đã bán trong khung hình ngay sau đó.
        Chỉ so từng ô icon vật phẩm (icon đặc), không so cả cột: vệt sáng trôi trên nền shop lướt qua khe giữa các icon
        làm cả cột chênh, tool tưởng bị che và chờ hết giờ (17/11: 16 lần / 333 refresh, mỗi lần 2s). Đo: vệt sáng làm ô
        icon chênh <= 4.2, bình thường <= 8.5 (ảnh nén), icon khác / bị che chênh >= 37.
        `bought`: y nút Buy các dòng đã mua trước đó trong lượt quét này: icon của chúng còn đang mờ dần sang xám lúc chụp
        `before` (19/11: mua Covenant rồi Friendship ngay -> icon Covenant đổi -> tưởng bị che, chờ hết 2s) -> bỏ qua.
        `timeout` mặc định: POST_BUY_SETTLE (Steam) / POST_BUY_SETTLE_ADB (giả lập)."""
        if timeout is None:
            timeout = POST_BUY_SETTLE_ADB if getattr(self, 'adb', False) else POST_BUY_SETTLE
        skip = [by, *bought]

        def other(buy_y):
            return all(abs(buy_y - b) > 8 for b in skip)
        expect = {y: ok for y, ok in self.row_states(before).items() if other(y)}
        ref = {y: icon for y, icon in self.vision.row_icons(before).items() if other(y + COIN_TO_BUY)}
        start = time.time()
        while True:
            changed = [y for y, ok in expect.items() if self.vision.buy_available(img, y) != ok]
            covered = self.vision.icons_changed(ref, self.vision.row_icons(img))
            if not changed and not covered:
                waited = time.time() - start
                if waited > 0.01:
                    self.trace(f'list back to normal {waited:.2f}s after buying (rows at y={by})')
                    self.diag(img, 'after_buy_back_to_normal')
                return img
            if time.time() - start > timeout:
                path = self.save_debug(img, 'after_buy')
                self.trace(f'list not back to normal {timeout:.1f}s after buying: Buy changed at {changed}, '
                           f'icons covered={covered} ({path})')
                return img
            self.nap(0.05)
            img = self.grab()

    def buy(self, key, by, score, list_end):
        self.check_time_limit()
        name = ITEMS[key]['name']
        price = ITEMS[key]['price']
        gold_before = self.stats.gold
        self.trace(t('log_found', name=name, score=score))

        def same_row(im):
            return any(ok and abs(y - by) <= 8 for _, y, ok in self.vision.find_item(im, key))

        popup = self.click_until((BUY_BTN_X, by), self.vision.is_buy_popup, same=same_row)
        if popup is None:
            self.leave_if_asked()
            path = self.save_debug(self.grab(), 'buy_no_popup')
            raise BotError(t('err_no_buy_popup', path=path))

        item_score = self.vision.popup_item_score(popup, key)
        deadline = time.time() + POPUP_RECHECK
        while item_score < POPUP_ITEM_THRESHOLD and time.time() < deadline:
            self.nap(0.05)
            im = self.grab()
            if self.vision.is_buy_popup(im):
                popup, item_score = im, self.vision.popup_item_score(im, key)
                if item_score >= POPUP_ITEM_THRESHOLD:
                    self.trace(f'buy popup: {name} matched {item_score:.2f} once the popup finished opening')
        if item_score < POPUP_ITEM_THRESHOLD:
            path = self.save_debug(popup, 'buy_wrong_item')
            closed, _ = self.close_popup(BUY_CANCEL, self.vision.is_buy_popup)
            raise BotError(t('err_wrong_item' if closed else 'err_wrong_item_open', name=name, score=item_score,
                             path=path))

        def same_popup(im):
            return self.vision.is_buy_popup(im) and self.vision.popup_item_score(im, key) >= POPUP_ITEM_THRESHOLD

        self.diag(popup, f'buy_{key}_popup')
        away, taps = Away(after_confirm=True), Taps()

        def press(img):
            closed, after_popup = self.close_popup(BUY_CONFIRM, self.vision.is_buy_popup, check=same_popup,
                                                  before_tap=lambda: not self.time_up(), first_frame=img, spends=True,
                                                  away=away, taps=taps)
            if closed is False:
                raise BotError(t('err_buy_popup_stuck', taps=TAPS))
            return closed, after_popup

        closed, after_popup = press(popup)
        if closed is None:
            self.close_popup(BUY_CANCEL, self.vision.is_buy_popup)
            raise ShopTimeUp()

        expected = gold_before - price if gold_before is not None else None
        stopped = False
        try:
            img = self.confirm('buy', 0, gold_before, expected, lambda im: not self.vision.buy_available(im, by),
                               f'buy_{key}', first_frame=after_popup, closed=closed, away=away, taps=taps, press=press,
                               proven=lambda im: self.vision.list_position(im) == list_end, name=name)
        except StopRequested:
            stopped = True
            self.log(t('log_stop_unconfirmed'), 'warn')
        self.stats.bought[key] += 1
        self.stats.gold_spent += price
        self.log(t('log_bought', name=name, n=self.stats.bought[key]), 'buy')
        self.emit()
        if stopped:
            raise StopRequested()
        return img

    def refresh(self, views):
        """views: {'top': ảnh, 'bottom': ảnh} của danh sách hiện tại (để nhận ra danh sách mới).
        self.stats.skystone phải vừa được đọc mới (baseline) ngay trước khi gọi."""
        before = {pos: self.vision.row_icons(im) for pos, im in views.items()}

        def new_list(im):
            pos = self.vision.list_position(im)
            if pos not in before:
                return False
            return self.vision.icons_changed(before[pos], self.vision.row_icons(im))

        stone_before = self.stats.skystone
        self.diag(views.get('bottom'), 'refresh_before')
        if self.stopping:
            raise StopRequested()
        self.check_time_limit()
        popup = self.click_until(REFRESH_BTN, self.vision.is_refresh_popup)
        if popup is None:
            self.leave_if_asked()
            path = self.save_debug(self.grab(), 'refresh_no_popup')
            raise BotError(t('err_no_refresh_popup', path=path))
        if self.stopping:
            self.close_popup(REFRESH_CANCEL, self.vision.is_refresh_popup)
            self.log(t('log_refresh_cancelled'), 'warn')
            raise StopRequested()
        away, taps = Away(after_confirm=True), Taps()

        def press(img):
            closed, after_popup = self.close_popup(REFRESH_CONFIRM, self.vision.is_refresh_popup, before_tap=self.may_go_on,
                                                   first_frame=img, spends=True, away=away, taps=taps)
            if closed is False:
                path = self.save_debug(self.grab(), 'refresh_popup_stuck')
                raise BotError(t('err_refresh_popup_stuck', taps=TAPS, path=path))
            self._list_end = 'top' if getattr(self, 'adb', False) and self.pointer_watched() else None
            return closed, after_popup

        closed, after_popup = press(popup)
        if closed is None:
            self.close_popup(REFRESH_CANCEL, self.vision.is_refresh_popup)
            self.log(t('log_refresh_cancelled'), 'warn')
            if not self.stopping:
                self.check_time_limit()
            raise StopRequested()

        expected = stone_before - REFRESH_COST if stone_before is not None else None
        stopped = False
        try:
            img = self.confirm('refresh', 1, stone_before, expected, new_list, 'refresh', first_frame=after_popup,
                               closed=closed, away=away, taps=taps, press=press)
        except StopRequested:
            stopped = True
            self.log(t('log_stop_unconfirmed'), 'warn')
        self.stats.refreshes += 1
        self.stats.skystone_spent += REFRESH_COST
        self.emit()
        if stopped:
            raise StopRequested()
        return img

    def confirm(self, kind, which, before, expected, settled_ok, tag, *, first_frame=None, closed=True, away=None, taps=None,
                press=None, proven=None, **names):
        """Chờ server xác nhận mua / refresh (`kind` 'buy' / 'refresh'; `which` 0 = vàng, 1 = Skystone) rồi cập nhật số.
        Không thấy dòng đã bán / danh sách mới -> dừng (báo rõ nếu game mất kết nối). Thấy rồi mà số không đọc được hoặc
        khác số dự kiến -> number_error, dùng số dự kiến và chạy tiếp.
        Popup lại hiện rõ -> `press(ảnh)`: chờ tiếp ở popup với các lần bấm đã có (`taps`).
        Trả về ảnh cuối cùng."""
        img = first_frame
        while True:
            if closed == 'lost':
                status, img, after = 'connection', None, None
            else:
                status, img, after = self.wait_result(which, expected, settled_ok, before=before, first_frame=img, away=away,
                                                      open_again=taps and taps.open_again, proven=proven)
            if status != 'popup':
                break
            closed, img = press(img)
        self.diag(img, f'{tag}_result_{status}')
        if status in ('timeout', 'connection'):
            path = self.save_debug(img if img is not None else self.grab(), f'{kind}_unverified')
            msg = t(f'err_{kind}_unverified', before=_fmt(before), after=_fmt(after), expected=_fmt(expected),
                    path=path, **names)
            raise BotError(t('err_connection', detail=msg) if status == 'connection' else msg)
        if status != 'ok' or after is None:
            self.number_error(which, after, expected, img)
            after = expected
        self._set_resource(which, after)
        self.expected[which] = after if expected is not None else None
        self.unsettled_since = None
        return img

    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        crash = None
        reason = t('stop_user')
        self._open_logfile()
        keep_awake(True)
        try:
            if not self.targets:
                raise BotError(t('err_no_targets'))
            prepare_emulator(self.win, self.auto_restore, self.log, t, restore_emulator, 'log_restored')
            self.ensure_shop()
            self.again_when_back(self.baseline, 0)
            self.again_when_back(self.baseline, 1)
            self.log(t('log_started', gold=_fmt(self.stats.gold), stone=_fmt(self.stats.skystone)))
            self.emit()
            img = None
            while not self.stopping:
                try:
                    if self.pause_point():
                        img = None
                        continue
                    stop_reason = None
                    views = {}
                    for to_top in (True, False):
                        if self.stopping:
                            break
                        self.check_time_limit()
                        reasons = []

                        def scan(im, list_end='top' if to_top else 'bottom'):
                            im, r = self.scan_and_buy(im, list_end)
                            reasons.append(r)
                            return im

                        img = self.scroll_list(to_top, on_arrive=scan, img=img)
                        views['top' if to_top else 'bottom'] = img
                        stop_reason = stop_reason or next((r for r in reasons if r), None)
                    if stop_reason:
                        reason = stop_reason
                        break
                    if self.stopping:
                        break
                    if self.pause_point():
                        img = None
                        continue
                    self.baseline(1, img)
                    stop_reason = self.limit_before_refresh()
                    if stop_reason:
                        reason = stop_reason
                        break
                    img = self.refresh(views)
                except ShopWasAway:
                    img = None
        except ShopTimeUp:
            reason = t('stop_shop_time_up')
        except StopRequested:
            reason = t('stop_user')
        except BotError as e:
            reason = t('err_prefix', e=e)
            self.failed = True
        except Exception as e:
            reason = t('err_unexpected', e=repr(e))
            self.failed = True
            crash = e
        if self.failed:
            self.dump_recent()
        self.stats.end = time.time()
        keep_awake(False)
        try:
            S = self.stats
            secs = int(S.elapsed())
            self.log(t('log_summary', refresh=S.refreshes, sky=S.skystone_spent, gold=S.gold_spent,
                       cov=S.bought['covenant'], mys=S.bought['mystic'], fp=S.bought['friendship'],
                       time=f'{secs // 60}:{secs % 60:02d}'))
            self.log(reason, 'error' if self.failed else 'done')
            self.write_history(reason)
        except Exception as e:
            self.log(t('err_history', e=e), 'error')
        finally:
            if self._logfile:
                self._logfile.close()
                self._logfile = None
            self._on_finish(reason)
        if crash is not None:
            self._on_crash(crash)

    def write_history(self, reason):
        """Thêm dòng của lần chạy này vào logs/history.csv. File đang mở trong Excel (bị khoá ghi) -> lưu tạm vào
        HISTORY_PENDING, lần ghi sau chép vào history.csv."""
        os.makedirs(LOGS, exist_ok=True)
        path = os.path.join(LOGS, 'history.csv')
        pending = os.path.join(LOGS, HISTORY_PENDING)
        header = [t('hist_start'), t('hist_minutes'), 'Refresh', t('hist_sky'), t('hist_gold'),
                  'Covenant', 'Mystic', 'Friendship', t('hist_reason')]
        S = self.stats
        rows = [[datetime.fromtimestamp(S.start).strftime('%Y-%m-%d %H:%M:%S'),
                 round(S.elapsed() / 60, 1), S.refreshes, S.skystone_spent, S.gold_spent,
                 S.bought['covenant'], S.bought['mystic'], S.bought['friendship'], reason]]
        if os.path.exists(pending):
            rows = _read_csv(pending)[0][1:] + rows
        try:
            _append_history(path, header, rows)
        except PermissionError:
            with open(pending, 'w', newline='', encoding='utf-8-sig') as f:
                csv.writer(f).writerows([header] + rows)
            self.log(t('log_history_pending', path=pending), 'warn')
            return
        if os.path.exists(pending):
            os.remove(pending)


def _read_csv(path):
    """(các dòng, có phải UTF-8 không). File bị Excel lưu lại kiểu ANSI thì đọc theo mã ANSI của Windows."""
    with open(path, 'rb') as f:
        raw = f.read()
    try:
        text, utf8 = raw.decode('utf-8-sig'), True
    except UnicodeDecodeError:
        text, utf8 = raw.decode('mbcs', errors='replace'), False
    return list(csv.reader(io.StringIO(text, newline=''))), utf8


def _append_history(path, header, rows):
    """Thêm `rows` vào history.csv. File cũ chưa có cột Friendship hoặc không phải UTF-8 (Excel lưu ANSI) thì ghi lại cả
    file thành UTF-8 qua file tạm (không để file nửa nọ nửa kia). PermissionError nếu file đang bị khoá."""
    if not os.path.exists(path):
        old, utf8 = [header], False
    else:
        old, utf8 = _read_csv(path)
        if old and 'Friendship' not in old[0]:
            old, utf8 = [header] + [r[:-1] + [''] + r[-1:] for r in old[1:]], False
        if utf8 and os.path.getsize(path):
            with open(path, 'rb') as f:
                f.seek(-1, os.SEEK_END)
                utf8 = f.read() == b'\n'
    if utf8:
        with open(path, 'a', newline='', encoding='utf-8-sig') as f:
            csv.writer(f).writerows(rows)
        return
    tmp = path + '.tmp'
    try:
        with open(tmp, 'w', newline='', encoding='utf-8-sig') as f:
            csv.writer(f).writerows((old or [header]) + rows)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def history_totals(rows):
    """Tổng của các dòng lịch sử (read_history): {'runs', 'refresh', 'sky', 'gold', 'covenant', 'mystic',
    'friendship'}. Ô trống / không phải số tính là 0."""
    def num(text):
        try:
            return int(float(text))
        except ValueError:
            return 0
    keys = ('refresh', 'sky', 'gold', 'covenant', 'mystic', 'friendship')
    totals = {k: sum(num(row[2 + i]) for row in rows) for i, k in enumerate(keys)}
    totals['runs'] = len(rows)
    return totals


def read_history(limit=200):
    """Các dòng của logs/history.csv, mới nhất trước: [bắt đầu, phút, refresh, Skystone, vàng,
    Covenant, Mystic, Friendship, lý do dừng]. File cũ chưa có cột Friendship thì cột đó để trống.
    `limit=None`: tất cả các dòng."""
    rows = []
    for name in ('history.csv', HISTORY_PENDING):
        try:
            rows += _read_csv(os.path.join(LOGS, name))[0][1:]
        except (OSError, csv.Error):
            pass
    out = []
    for row in rows:
        if len(row) == 8:
            row = row[:-1] + [''] + row[-1:]
        if len(row) == 9:
            out.append(row)
    return out[::-1][:limit]


def history_files():
    """Hai file lịch sử, theo thứ tự read_history đọc: history.csv rồi các dòng đang chờ ghi."""
    return [os.path.join(LOGS, name) for name in ('history.csv', HISTORY_PENDING)]


def snapshot_history():
    """{đường dẫn: nội dung (bytes), None nếu chưa có file} của history_files(): để hoàn tác một lần xoá."""
    out = {}
    for path in history_files():
        try:
            with open(path, 'rb') as f:
                out[path] = f.read()
        except FileNotFoundError:
            out[path] = None
    return out


def _write_bytes(path, data):
    """Ghi cả file qua file tạm rồi os.replace (không để file nửa nọ nửa kia); data None thì xoá file.
    PermissionError nếu file đang bị khoá (mở trong Excel)."""
    if data is None:
        if os.path.exists(path):
            os.remove(path)
        return
    tmp = path + '.tmp'
    try:
        with open(tmp, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _write_snapshot(old, new):
    """Ghi các file có nội dung khác nhau giữa hai ảnh chụp `old` -> `new`. Một file bị khoá: trả lại các file đã ghi
    như `old` rồi báo PermissionError, để không file nào đổi một nửa."""
    written = []
    try:
        for path, data in new.items():
            if data != old.get(path):
                _write_bytes(path, data)
                written.append(path)
    except PermissionError:
        for path in written:
            _write_bytes(path, old.get(path))
        raise


def delete_history(rows):
    """Xoá các lần chạy `rows` (các dòng như read_history trả về) khỏi history.csv / history_pending.csv. Mỗi dòng được
    chọn xoá đúng một dòng trong file, dòng mới nhất trước (hai dòng giống hệt nhau: chọn một thì còn một). File cũ 8 cột
    được thêm cột Friendship như _append_history; file được ghi lại thành UTF-8 qua file tạm; history_pending.csv hết dòng
    thì xoá luôn. Trả về (trước, sau): hai ảnh chụp snapshot_history() để hoàn tác (restore_history) và số dòng đã xoá.
    PermissionError nếu một file đang bị khoá: khi đó không file nào bị đổi."""
    want = collections.Counter(tuple(row) for row in rows)
    before = snapshot_history()
    after, removed = {}, 0
    for path in reversed(history_files()):
        data = before[path]
        if data is None:
            after[path] = None
            continue
        table, _ = _read_csv(path)
        header, body = (table[0], table[1:]) if table else ([], [])
        if header and 'Friendship' not in header:
            header = header[:-1] + ['Friendship'] + header[-1:]
        keep = []
        for row in reversed(body):
            full = row[:-1] + [''] + row[-1:] if len(row) == 8 else row
            if len(full) == 9 and want[tuple(full)] > 0:
                want[tuple(full)] -= 1
                removed += 1
                continue
            keep.append(full)
        if len(keep) == len(body):
            after[path] = data
            continue
        if not keep and path.endswith(HISTORY_PENDING):
            after[path] = None
            continue
        text = io.StringIO()
        csv.writer(text).writerows(([header] if header else []) + keep[::-1])
        after[path] = text.getvalue().encode('utf-8-sig')
    after = {path: after[path] for path in history_files()}
    _write_snapshot(before, after)
    return before, after, removed


def restore_history(before, after):
    """Hoàn tác delete_history: ghi lại `before` nếu các file vẫn đúng như `after` (chưa có lần chạy mới ghi thêm, chưa
    sửa tay). Trả về True nếu đã hoàn tác; PermissionError nếu file đang bị khoá."""
    if snapshot_history() != after:
        return False
    _write_snapshot(after, before)
    return True


def scan_once(window: GameWindow, auto_restore=False, log=None):
    """Quét thử cả nửa trên và nửa dưới danh sách (chỉ cuộn, không bấm nút nào).
    Trả về báo cáo dạng chữ và lưu ảnh đánh dấu. auto_restore: giả lập chụp qua cửa sổ đang thu nhỏ thì mở lại trước
    (Steam: ensure_game_size của app đã mở lại); game bị thu nhỏ giữa lúc quét thì bot của lần quét mở lại như khi chạy
    (tắt: báo luôn, không chờ người dùng vì quét thử không có nút Dừng). `log`: nhật ký (đã tự mở lại, chuột trên
    game...)."""
    if not window.alive():
        return t('scan_no_window')
    if auto_restore and getattr(window, 'prepare', None) and window.minimized():
        restore_emulator(window, (lambda: log(t('log_restored'), 'warn')) if log else None)
    if window.offscreen():
        return t('scan_offscreen')
    img = window.capture()
    if img is None:
        return t('scan_no_capture')
    width = window.content_width()
    if width < MIN_CONTENT_W:
        return (t('scan_small', width=width, min=MIN_CONTENT_W) if width and not window.minimized() else
                t('scan_minimized'))
    bot = ShopBot(window, Limits(), {k: True for k in ITEMS}, auto_restore=auto_restore, log=log or (lambda *a: None),
                  wait_user=False, diagnostics=False)
    v = bot.vision
    lines = []
    if not v.is_shop(img):
        return t('scan_not_shop')
    if v.resource_boxes(img)[0] is None:
        lines.append(t('scan_no_icons'))
    try:
        gold, stone = bot.again_when_back(bot.read_steady, 0), bot.again_when_back(bot.read_steady, 1)
    except BotError as e:
        return '\n'.join(lines + [_scan_error(e)])
    lines.append(t('scan_resources', gold=_fmt(gold), stone=_fmt(stone)))
    if gold is None or stone is None:
        lines.append(t('hint_unreadable'))
    os.makedirs(LOGS, exist_ok=True)
    saved = False
    for to_top in (True, False):
        half = t('scan_top_half') if to_top else t('scan_bottom_half')
        try:
            img = bot.again_when_back(bot.scroll_list, to_top)
        except BotError as e:
            lines.append(f'{half}: {_scan_error(e)}')
            continue
        marked = img.copy()
        parts = []
        for key, tmpl in v.items.items():
            hits = v.find_item(img, key)
            state = (', '.join(f'{t("scan_in_stock") if a else t("scan_sold")} ({s:.2f})' for s, _, a in hits)
                     or t('scan_none'))
            parts.append(f'{ITEMS[key]["name"]}: {state}')
            for s, by, a in hits:
                y = by - BUY_BTN_DY
                cv2.rectangle(marked, (ICON_X, y), (ICON_X + ICON_SIZE, y + ICON_SIZE), (0, 255, 0) if a else (0, 0, 255), 2)
                cv2.circle(marked, (BUY_BTN_X, by), 6, (0, 255, 255), 2)
        path = os.path.join(LOGS, f'scan_{"top" if to_top else "bottom"}.png')
        if imwrite(path, marked):
            saved = True
        lines.append(f'{half}: ' + ' | '.join(parts))
    if saved:
        lines.append(t('scan_marked', path=os.path.join(LOGS, 'scan_top.png')))
    return '\n'.join(lines)


def _scan_error(e):
    """Lỗi giữa lúc quét thử -> chữ trong báo cáo. Cửa sổ game bị thu nhỏ / tràn ra ngoài màn hình / quá nhỏ
    (WindowProblem): chữ của quét thử, nói cách sửa rồi quét lại như khi thấy lúc bắt đầu quét. Lỗi khác: giữ nguyên."""
    kind = getattr(e, 'kind', None)
    if kind == 'wait_minimized':
        return t('scan_minimized')
    if kind == 'wait_offscreen':
        return t('scan_offscreen')
    if kind == 'wait_small':
        return t('scan_small', width=e.width, min=MIN_CONTENT_W)
    return str(e)


def _fmt(n):
    return '?' if n is None else f'{n:,}'
