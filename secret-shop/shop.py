"""All coordinates are on the BASE_W x BASE_H frame (shared/base_frame.py), then scaled to the window size."""
from __future__ import annotations

import collections
import csv
import ctypes
import glob
import io
import os
import shutil
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime

import cv2
import numpy as np

from i18n import t
from adb_game import restore_emulator
from base_layout import RATIO_TOL, BaseEmuWindow, to_base
from bot_base import (FROZEN_WAIT, DiagBuffer, is_picture_frozen, prepare_emulator,
                      recover_frozen_capture, template_best)
from ocr import NumberReader
from run_log import RunLog
from run_waits import (ANSWER_WAIT, CONNECTION_TAP_EVERY, CONNECTION_WAIT, LONG_WAIT, MIN_CONTENT_W, PICTURE_WAIT,
                       POINTER_STILL, POINTER_TIMEOUT, SAME_LOSS, SPINNER_POLL, TAPS, UNKNOWN_WAIT, RunWaits)
import steam_window
import tap_random
from steam_window import (BASE_W, BASE_H, CLICK_HOLD, CLICK_MOVE_DELAY, CONN_BAND_ROW, CONN_EDGES,  # noqa: F401
                          CONN_PLAIN_Y, CONNECTION_TAP, MIN_SHARP_W, connection_band, connection_loading, connection_plain, imread,
                          imwrite, imwrite_jpg, keep_awake)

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
NOTICE_CORNER = (936, 532, BASE_W, BASE_H)
MIN_CONTENT_H = round(MIN_CONTENT_W * BASE_H / BASE_W)
BUTTON_GONE = 0.5
CONNECTION_CONFIRM_WAIT = 0.15
SERVER_TIMEOUT = 15.0
CONFIRM_AFTER_SEEN = 0.3
OPEN_SHOP_WAIT = 10.0
SETTLE_WAIT = 1.5
LIST_WAIT = 4.0
SCROLL_BOUNCE_WAIT = 1.25
READ_WAIT = 4.0
READ_WAIT_AGAIN = 1.0
BANNER_WAIT = 8.0
NOTICE_WAIT = 15.0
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
TAP_DELAY = (tap_random.SHOP_DELAY[0], tap_random.SHOP_DELAY[1])
TAP_HOLD = (tap_random.SHOP_HOLD[0], tap_random.SHOP_HOLD[1])
TAP_BOX = tap_random.TAP_BOX
BUY_ROW_BOX = (865, 1, 136, 38)
BUTTON_BOXES = {
    REFRESH_BTN: (163, 496, 224, 46),
    REFRESH_CONFIRM: (560, 345, 148, 45),
    REFRESH_CANCEL: (400, 345, 148, 45),
    BUY_CONFIRM: (561, 382, 226, 44),
    BUY_CANCEL: (361, 382, 147, 44),
}
LIST_TOP_Y = 55
TAP_OFFSET_WIDE = tap_random.TAP_OFFSET
SCROLL_OFFSET = tap_random.SCROLL_OFFSET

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
BUTTONS = {
    REFRESH_BTN: ('Refresh', 'refresh_popup'),
    REFRESH_CONFIRM: ('Confirm refresh', 'refresh_popup'),
    REFRESH_CANCEL: ('Cancel refresh', 'refresh_popup'),
    BUY_CONFIRM: ('Confirm buy', 'buy_popup'),
    BUY_CANCEL: ('Cancel buy', 'buy_popup'),
    CONNECTION_TAP: ('Reconnect', 'connection_lost'),
}
BUY_BUTTON = ('Buy', 'buy_popup')
PASSING_SCREENS, PASSING = ('covered', 'unknown'), 0.5
STOP_OR_TIME = 'Stop or the time limit'

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass


def move_old_data(old=None, new=None):
    """Moves data from %LOCALAPPDATA%\\E7SecretShop (up to 2.3.0) into DATA; copies and keeps the old item if a move
    fails. Never overwrites anything in DATA. Returns True if at least one item was moved."""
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
    """Copies settings.json and logs/ stored next to the program (older versions) into DATA. Never deletes the old
    copy or overwrites DATA. Returns the list of what was copied."""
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
    """`code`: a word for the log that does not depend on the language, by default the i18n key of the text."""

    def __init__(self, msg, code='bot_error'):
        super().__init__(msg)
        self.code = code


def failure(key, **values):
    return BotError(t(key, **values), key)


class ConnectionLost(BotError):
    pass


class WindowProblem(BotError):
    """Raised for a minimized / off-screen / too small game window when the bot does not wait (wait_user=False).
    `kind`: 'wait_minimized' / 'wait_offscreen' / 'wait_small' (as Stats.status)."""

    def __init__(self, msg, kind):
        super().__init__(msg, kind)
        self.kind = kind


class ShopTimeUp(Exception):
    pass


class ShopWasAway(Exception):
    pass


class WrongItem(Exception):
    """args: the picture of the buy popup, its match score with the wanted item."""


class StopRequested(Exception):
    pass


class GameWindow(steam_window.GameWindow):
    CHECK_OFFSCREEN = True
    NO_RECT_ERROR = 'err_minimized'
    WHEEL_INTERVAL = 0.008

    def error(self, key):
        return failure(key)


def _red_minus_blue(im):
    return im[:, :, 2].astype(np.float32) - im[:, :, 0].astype(np.float32)


def find_resource_boxes(img, gold_icon, stone_icon, gold_rmb=None):
    """Areas are located from the icons: the resource bar is right-aligned and shifts when event icons come and go."""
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


def shop_view(img, device=None):
    """The middle BASE_W columns of the to_base() picture: the shop and its popups are centred at every ratio, and gold /
    Skystone (right aligned) stay inside them because the game caps its width at MAX_CONTENT_W."""
    img = to_base(img, device)
    dx = (img.shape[1] - BASE_W) // 2
    return np.ascontiguousarray(img[:, dx:dx + BASE_W]) if dx else img


class ShopEmuWindow(BaseEmuWindow):
    """Any landscape emulator screen as a BASE_W x BASE_H shop_view(); _to_device() is its inverse."""

    def _scale(self, img):
        return shop_view(img, self.size)

    def _to_device(self, bx, by):
        if not self.size[0]:
            self.capture_raw()
        w, h = self.size
        if w and w / h > BASE_W / BASE_H + RATIO_TOL:
            bx += (round(w * BASE_H / h) - BASE_W) // 2
        return super()._to_device(bx, by)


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

    def _mark(self, img, mark, region):
        """Returns (match score, relative brightness): matching alone ignores brightness."""
        score, (x, y) = self.best(img, mark, region)
        th, tw = mark.shape[:2]
        return score, img[y:y + th, x:x + tw].mean() / max(1.0, float(mark.mean()))

    def _is_clear(self, img, mark, region):
        score, bright = self._mark(img, mark, region)
        return score >= SCREEN_THRESHOLD and bright > 0.7

    def _shop_mark(self, img):
        """The Refresh button, the sign of being in Secret Shop."""
        return self._mark(img, self.shop_mark, SHOP_MARK_REGION)

    def is_shop(self, img):
        """A popup darkens the background, so brightness is checked too."""
        return self._is_clear(img, self.shop_mark, SHOP_MARK_REGION)

    def is_shop_covered(self, img):
        """Shop darkened: the game is waiting for the server (spinner), reports a lost connection, or shows a popup."""
        score, bright = self._shop_mark(img)
        return score >= SCREEN_THRESHOLD and bright <= 0.7

    @staticmethod
    def is_loading(img):
        return connection_loading(img)

    @staticmethod
    def has_notice(img):
        """A Steam notification in the bottom right corner: one flat bluish colour, where the shop shows brown wood."""
        x0, y0, x1, y1 = NOTICE_CORNER
        corner = img[y0:y1, x0:x1].reshape(-1, 3).astype(np.float32)
        blue, _, red = corner.mean(axis=0)
        return bool(blue - red > 5 and corner.std(axis=0).max() < 3)

    def is_connection_error(self, img):
        """Matched by shape / colour, not text, so it works in any game language. Refresh / Buy popups use the same
        band style but have buttons."""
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

    def is_buy_popup_clear(self, img):
        """Not under the darkening loading overlay, which is_buy_popup still matches."""
        return self._is_clear(img, self.buy_popup, BUY_POPUP_REGION)

    def is_refresh_popup_clear(self, img):
        return self._is_clear(img, self.refresh_popup, REFRESH_POPUP_REGION)

    def diagnose(self, img):
        shop_score, shop_bright = self._shop_mark(img)
        buy = self.best(img, self.buy_popup, BUY_POPUP_REGION)[0]
        ref = self.best(img, self.refresh_popup, REFRESH_POPUP_REGION)[0]
        conn = int(self.is_connection_error(img))
        return f'shop={shop_score:.2f}(b={shop_bright:.2f}) buy={buy:.2f} refresh={ref:.2f} conn={conn}'

    def find_item(self, img, key):
        """Returns a list of (score, Buy button y, in stock) for every row holding item `key`."""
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
        ys = [y for _, _, y in self._coins(img)]

        def near(v):
            return any(abs(y - v) <= 6 for y in ys)

        if near(LIST_TOP_COIN_Y) and not near(LIST_TOP_COIN_Y + 55):
            return 'top'
        if near(LIST_BOTTOM_COIN_Y) and not near(LIST_BOTTOM_COIN_Y + 54):
            return 'bottom'
        return 'middle'

    def row_icons(self, img):
        """Returns {gold coin y in the price column: grayscale item icon of that row} for rows with a fully visible icon."""
        out = {}
        for _, _, y in self._coins(img):
            top = y + COIN_TO_BUY - BUY_BTN_DY
            if 0 <= top and top + ICON_SIZE <= BASE_H:
                out[y] = cv2.cvtColor(img[top:top + ICON_SIZE, ICON_X:ICON_X + ICON_SIZE],
                                      cv2.COLOR_BGR2GRAY).astype(np.int16)
        return out

    @staticmethod
    def icons_changed(old, new):
        """Compares icon by icon, not the column mean: consecutive lists share many rows, so the mean differs by only ~5,
        while a changed icon differs by >= 37 and noise by <= 1."""
        diffs = [float(np.abs(icon - old[min(old, key=lambda z: abs(z - y))]).mean())
                 for y, icon in new.items() if old and min(abs(z - y) for z in old) <= 4]
        return bool(diffs) and max(diffs) > NEW_LIST_ICON_DIFF

    def popup_item_score(self, img, key):
        return max(self.best(img, t, POPUP_ICON_REGION)[0] for t in self.popup_items[key])

    def resource_boxes(self, img):
        return find_resource_boxes(img, self.res_gold, self.res_stone, self._res_gold_rmb)

    def read_resources(self, img, expect=(None, None)):
        """Returns (gold, Skystone). `expect`: expected value of each (see `accept` in NumberReader.read)."""
        gold_box, stone_box = self.resource_boxes(img)
        if gold_box is None:
            return None, None
        return self.numbers.read(img, gold_box, expect[0]), self.numbers.read(img, stone_box, expect[1])

    def read_resource(self, img, which, expected=None):
        box = self.resource_boxes(img)[which]
        return self.numbers.read(img, box, expected) if box is not None else None


@dataclass
class Loss:
    """`since`, `tapped`: loss_time(), the spinner counts. The rest: `clock`, game_time()."""
    since: float
    clock: object
    tapped: float = 0.0
    seen: float = 0.0
    covered_since: float | None = None

    def tap(self, at):
        self.tapped = at
        self.seen = self.covered_since = self.clock()

    def look(self, covered):
        now = self.clock()
        if covered:
            self.covered_since = self.covered_since or now
        elif self.covered_since is not None:
            self.seen += now - self.covered_since
            self.covered_since = None

    def is_over(self):
        return (self.covered_since or self.clock()) - self.seen >= SAME_LOSS


@dataclass
class Taps:
    count: int = 0
    refused: bool = False
    first: float | None = None
    offered_since: float | None = None
    missed_since: float | None = None
    settled: np.ndarray | None = None
    open_again: object = None
    unanswered: int = 0
    diff: float = 0.0
    matched_at: float | None = None


class Away:
    def __init__(self, clock, after_confirm=False, started=None):
        self.clock = clock
        self.after_confirm = after_confirm
        self.started = clock() if started is None else started
        self.was_lost = False
        self.loss = self.message_since = None

    def back(self):
        was_away = self.loss is not None
        if was_away:
            self.started += self.clock() - self.message_since
        self.loss = self.message_since = None
        return was_away

    def confirm_message(self):
        if self.loss is not None:
            return True
        now = self.clock()
        if self.message_since is None:
            self.message_since = now
            return False
        return now - self.message_since >= CONNECTION_CONFIRM_WAIT


@dataclass
class Limits:
    """Limits of one run (0 = no limit)."""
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
            if self.pause_start is not None:
                self.paused_secs += time.time() - self.pause_start
                self.pause_start = None

    def elapsed(self):
        with self._pause_lock:
            now = self.end or time.time()
            paused = self.paused_secs + (now - self.pause_start if self.pause_start else 0.0)
            return now - self.start - paused


def run_estimate(s: Stats, L: Limits):
    """Returns (done fraction 0..1, seconds left, expected total refreshes), None if unknown; first limit hit wins.
    Time limit uses s.elapsed() (pauses excluded), like time_up(). Must match Android RunEstimate.of."""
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


class ShopBot(RunWaits, RunLog):
    loss = None
    unproven = False        # a Confirm was tapped and its result is not known yet
    _spinner_known = 0.0    # spinner_secs up to which the shop list was looked at again
    unsettled_since = None
    logfile = os.devnull
    stop_code = ''
    _picture, _picture_at, _described_at = None, 0.0, 0.0
    _screen, _screen_at, _passing_since = None, 0.0, None
    _tapped = _held_back = None
    popup_seen_at = 0.0
    StopRequested = StopRequested
    _notice_stays = False
    _try = 1

    def __init__(self, window: GameWindow, limits: Limits, targets: dict,
                 auto_restore=False, log=print, on_stats=None, on_finish=None, tap_delay=False, tap_offset=False,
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
        self._tap_img = None
        self.limits = limits
        self.targets = [k for k, on in targets.items() if on]
        self.auto_restore = auto_restore
        self.wait_user = wait_user
        self.tap_delay = tap_delay
        self.tap_offset = tap_offset
        self.vision = Vision()
        self.stats = Stats()
        self.on_log = log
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
        self._cursor = None
        self._cursor_moved = 0.0
        self._cursor_seen = False
        self._slow_logged_at = 0.0

    def on_log(self, line, level='info'):
        pass

    def prune_pictures(self):
        """A failed run has *_error_* pictures. Leaves room for this run: at most DIAG_KEEP_RUNS of each kind."""
        kept = {True: 0, False: 0}
        for folder in sorted(glob.glob(os.path.join(LOGS, 'diag', 'run_*')), reverse=True):
            failed = bool(glob.glob(os.path.join(folder, '*_error_*')))
            kept[failed] += 1
            if kept[failed] >= DIAG_KEEP_RUNS:
                shutil.rmtree(folder, ignore_errors=True)

    def screen_is(self, screen):
        """One line per change. Only for what the caller already found out: no lookup for the log. A covered or unknown screen
        that passes within PASSING s (every popup that opens or closes) has no line of its own."""
        if screen == self._screen:
            self._passing_since = None
            return
        since = now = time.perf_counter()
        if screen in PASSING_SCREENS:
            since = self._passing_since = self._passing_since or now
            if now - since < PASSING:
                return
        self._passing_since = None
        if self._tapped:
            button, at = self._tapped
            how = f'{(since - at) * 1000:.0f} ms after {button}'
        else:
            how = f'after {(since - self._screen_at) * 1000:.0f} ms'
        self._tapped = None
        self._screen, self._screen_at = screen, since
        self.trace(f'screen {screen} {how}')

    def held_back(self, button, reason):
        if self._held_back != (button, reason):
            self._held_back = (button, reason)
            self.trace(f'tap {button} held back: {reason}')

    def trace_picture(self, img, tag):
        self._described_at = time.perf_counter()

        def describe():
            fh, fw = img.shape[:2]
            raw = getattr(self.win, 'last_raw', None)
            size = f' raw={raw.shape[1]}x{raw.shape[0]}' if raw is not None and raw.shape[:2] != img.shape[:2] else ''
            return f'[diag] {tag} frame={fw}x{fh}{size} {self.vision.diagnose(img)}'
        self.trace(describe)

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
        """Saved even when diagnostics = False."""
        frames = list(self._recent)
        if not frames:
            return
        try:
            last = frames[-1][0]
            for ts, buf in frames:
                buf.tofile(self._diag_path(f'{tag}_{ts - last:+.2f}s'))
            self.trace(f'saved the last {len(frames)} frames before the error to diag/run_{self._run_id}')
        except OSError:
            pass

    def stop(self):
        self._stop.set()

    def pause(self):
        """Pauses at the next safe point (start of a scan / right before refresh), never in the middle of a purchase."""
        self._pause.set()

    def pause_point(self):
        """On resume, rechecks the shop screen and rereads gold / Skystone: the user may have played meanwhile.
        Paused time does not count as run time. Returns True if it paused."""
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

    def sleep(self, t):
        self._stop.wait(t)

    def nap(self, interval):
        """Emulator (ADB): the last screencap (~0.2 s) already was the wait, so sleep only the rest of `interval`.
        Steam window: sleep the full `interval`."""
        if getattr(self, 'adb', False):
            interval -= self._grab_secs
            if interval <= 0:
                return
        time.sleep(interval)

    @property
    def paused_secs(self):
        return self.stats.paused_secs

    @property
    def loss_since(self):
        return None if self.loss is None or self.loss.is_over() else self.loss.since

    def failure(self, key, img=None, tag=None, **kw):
        return ConnectionLost(t(key, detail=self.save_debug(img, tag)), key)

    def holds_spinner(self):
        if self.stopping:
            if not self.unproven:
                raise StopRequested()
            time.sleep(SPINNER_POLL)    # the wait of grab() ends at once after Stop
        return True

    def picture(self, timeout=PICTURE_WAIT):
        try:
            return self._next_picture(timeout)
        finally:
            self.stats.end_pause()

    def _next_picture(self, timeout):
        deadline = time.time() + timeout
        warned = None
        restored = False
        missing_since = None
        while True:
            if not self.win.alive():
                raise failure('err_game_closed')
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
                    if missing_since is not None:
                        self.trace(f'picture back after {time.perf_counter() - missing_since:.1f} s')
                    self._remember(img)
                    self._picture, self._picture_at = img, time.perf_counter()
                    return img
            if missing_since is None:
                missing_since = start
                self.trace(lambda: f'no picture: captured={img is not None} width={self.win.content_width()} '
                                   f'minimized={self.win.minimized()} offscreen={self.win.offscreen()}')
            if img is not None and width and not self.win.minimized():
                problem = (t('wait_small', min=MIN_CONTENT_W, min_h=MIN_CONTENT_H),
                           t('err_small', min=MIN_CONTENT_W, min_h=MIN_CONTENT_H), 'wait_small')
            elif self.win.minimized():
                if self.auto_restore:
                    self.win.restore_no_focus()
                    if not restored:
                        self.log(t('log_restored'), 'warn')
                        restored = True
                else:
                    problem = (t('wait_minimized'), t('err_minimized'), 'wait_minimized')
            elif self.win.offscreen():
                problem = (t('wait_offscreen'), t('err_offscreen'), 'wait_offscreen')
            if problem and problem != warned:
                if not self.wait_user:
                    raise WindowProblem(problem[1], problem[2])
                self.log(problem[0], 'warn')
                if warned is None:
                    self.stats.begin_pause()
                warned = problem
                self.stats.status = problem[2]
                self.emit()
            if problem:
                deadline = time.time() + timeout
            if self.stopping and warned:
                self.log(t('err_stopped_waiting'), 'warn')
                raise StopRequested()
            if time.time() > deadline:
                self.trace(f'no picture for {time.perf_counter() - missing_since:.1f} s')
                raise failure('err_no_capture')
            self._list_end = None
            time.sleep(0.3)

    def watch_pointer(self):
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
        return getattr(self.win, 'cursor_on_game', None) is not None and getattr(self.win, 'hwnd', None) != 0

    def pointer_busy(self):
        return self._cursor is not None and time.time() - self._cursor_moved < POINTER_STILL

    def wait_pointer(self):
        """Returns True if it had to wait: the user may have used the game, so the screen must be checked again."""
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
                    raise failure('err_pointer', secs=POINTER_TIMEOUT)
                time.sleep(0.05)
                self.watch_pointer()
        finally:
            self.stats.status = None
            self.emit()
        self.log(t('log_pointer_back'))
        self.unsettled_since = None
        return True

    def _jitter(self, bx, by, spread):
        return tap_random.jitter(bx, by, spread)

    def _sleep_delay(self):
        if self.tap_delay:
            self._stop.wait(tap_random.delay_s(True, shop=True))

    def _tap_point(self, bx, by):
        if (bx, by) == CONNECTION_TAP:
            return self._jitter(bx, by, TAP_OFFSET_WIDE)
        if (bx, by) in BUTTON_BOXES:
            cx, cy, w, h = BUTTON_BOXES[(bx, by)]
        else:
            cx, dy, w, h = BUY_ROW_BOX
            cy = by + dy
        return tap_random.jitter_box(cx, cy, w, h, enabled=True, min_y=LIST_TOP_Y)

    def ready(self, check, fresh=False):
        """If it had to wait for the real mouse or the server, or with `fresh`, the screen must pass `check(img)` on a new picture, else wait
        until it does: the popup may have closed, changed or been covered. ADB without either does not capture.
        Returns True if the newest picture was checked."""
        paused = self.wait_pointer()
        if self.adb and not paused and not fresh:
            return False
        spinner_secs = self.spinner_secs
        img = self.grab()
        if (paused or fresh or self.spinner_secs != spinner_secs) and check is not None:
            self.wait_back(img, check, True)
            return True
        return False

    def click(self, bx, by, check=None, before_tap=None, fresh=False, stop_blocks=False):
        """`check(img)`, `fresh`: see ready(). `before_tap()` runs right before the tap, after TAP_DELAY and ready() (the user may
        have pressed Stop meanwhile); False means do not tap. `stop_blocks`: Stop pressed after that, until the button goes
        down, also prevents the tap. Returns True if tapped."""
        button = BUTTONS.get((bx, by), BUY_BUTTON)[0]
        decided_at = self._picture_at
        self._sleep_delay()
        if self.ready(check, fresh):
            decided_at = self._picture_at
        if self.tap_offset:
            bx, by = self._tap_point(bx, by)
        newest_at = self._picture_at
        if before_tap is not None and not before_tap():
            return False
        if self._picture_at != newest_at:
            decided_at = self._picture_at
        age = time.perf_counter() - decided_at
        self._tap_img = self._picture
        hold = tap_random.hold_s(self.tap_delay, shop=True)
        options = {} if hold is None else {'hold': hold}
        if stop_blocks:
            options['before_down'] = self.hold_after_stop
        try:
            self.win.click(bx, by, **options)
        except StopRequested:
            return False
        self._tapped, self._held_back = (button, time.perf_counter()), None
        nth = '' if button == 'Reconnect' else f' try {self._try}/{TAPS}'
        self.trace(f'tap {button} ({bx:.0f}, {by:.0f}){nth} picture={age * 1000:.0f} ms: sent')
        return True

    def wheel(self, bx, by, notches, ready=True):
        if ready:
            self._sleep_delay()
            self.ready(self.vision.is_shop)
        if self.tap_offset:
            dx, dy = tap_random.scroll_shift(True)
            bx, by = bx + dx, max(0.0, min(BASE_H - 1.0, by + dy))
        self.win.wheel(bx, by, notches)

    def drag(self, bx, by0, by1, ready=True):
        if ready:
            self._sleep_delay()
            self.ready(self.vision.is_shop)
        if self.tap_offset:
            dx, dy = tap_random.scroll_shift(True)
            bx = bx + dx
            by0, by1 = tap_random.shift_drag_y(by0, by1, dy, BASE_H - 1.0)
        self.win.drag(bx, by0, by1)

    def _small(self, img):
        y0, y1 = MOTION_Y
        gray = cv2.cvtColor(img[y0:y1], cv2.COLOR_BGR2GRAY)
        return np.hstack([gray[:, x0:x1] for x0, x1 in MOTION_COLUMNS]).astype(np.int16)

    def wait_stable(self, timeout=LIST_WAIT, interval=0.05, want=None):
        prev = None
        prev_at = self.game_time()
        still_since = None
        calm = 0
        at = prev_at
        img = self.grab()
        started = self.game_time()
        deadline = started + timeout
        while self.game_time() < deadline:
            if want is not None and not self.vision.is_shop(img):
                return img
            small = self._small(img)
            if prev is not None and np.abs(small - prev).mean() < STILL_DIFF:
                if calm == 0:
                    still_since = prev_at
                calm += 1
                if calm >= 2 or (getattr(self, 'adb', False) and getattr(self, '_grab_secs', 0.0) >= interval
                                 and still_since is not None and at - still_since >= 2 * interval):
                    if want is None or self.vision.list_position(img) == want or self.game_time() - started >= SCROLL_BOUNCE_WAIT:
                        if self.game_time() - started > LONG_WAIT:
                            self.trace(f'list still after {self.game_time() - started:.1f} s')
                        return img
            else:
                calm = 0
                still_since = None
            prev, prev_at = small, at
            self.nap(interval)
            at = self.game_time()
            img = self.grab()
        self.trace(f'list still moving after {timeout:.1f} s')
        return img

    def wait_for(self, cond, timeout, interval=0.05):
        deadline = self.game_time() + timeout
        while True:
            img = self.grab()
            if cond(img):
                return img
            if self.game_time() > deadline:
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
            self.trace_picture(img, tag)
        return path

    def emit(self):
        self._on_stats(self.stats)

    def _set_resource(self, which, value):
        if which == 0:
            self.stats.gold = value
        else:
            self.stats.skystone = value

    def read_steady(self, which, img=None, timeout=READ_WAIT):
        """which: 0 gold, 1 Skystone. Accepts only 3 identical consecutive reads; `img` is the first frame.
        Waits BANNER_WAIT extra (once per call) only if a banner hides the icons. Raises StopRequested on Stop."""
        name = 'gold' if which == 0 else 'Skystone'
        vals = []
        started = self.game_time()
        deadline = started + timeout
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
                    if self.game_time() - started > LONG_WAIT:
                        self.trace(f'{name} read after {self.game_time() - started:.1f} s, banner={banner_extended}')
                    return vals[0]
                if self.game_time() >= deadline:
                    if not banner_extended and self.vision.resource_boxes(last)[0] is None:
                        banner_extended = True
                        deadline = self.game_time() + BANNER_WAIT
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
        if (which, True) not in self._number_errors_logged:
            self.trace(f'{name} not steady after {self.game_time() - started:.1f} s: last readings {vals}, banner={banner_extended}')
        return None

    def number_error(self, which, seen, expected, img=None):
        """which: 0 gold, 1 Skystone; `seen` None = unreadable. Does not stop: counted in stats.number_errors (app
        offers a bug report at the end); each error kind is logged with a picture only once per run."""
        self.stats.number_errors += 1
        name = t('gold') if which == 0 else 'Skystone'
        self.trace(f'{NUMBER_ERROR} which={which} seen={seen} expected={expected}')
        kind = (which, seen is None)
        if kind in self._number_errors_logged:
            return
        self._number_errors_logged.add(kind)
        img = self.grab() if img is None else img
        self.save_debug(img, 'number_unread' if seen is None else 'number_differs')

        def what_was_seen():
            box = self.vision.resource_boxes(img)[which]
            return f'number box={box} ' + (self.vision.numbers.describe(img, box) if box else 'the icons are not in sight')
        self.trace(what_was_seen)
        if seen is not None:
            self.log(t('log_number_differs', name=name, seen=_fmt(seen), number=_fmt(expected)), 'warn')
        elif expected is not None:
            self.log(t('log_number_unread', name=name, number=_fmt(expected)), 'warn')
        else:
            self.log(t('log_number_unknown', name=name), 'warn')

    def baseline(self, which, img=None):
        """If unreadable or below the value expected from the last action, reports number_error and uses the expected
        value, never an old one."""
        val = self.read_steady(which, img, READ_WAIT_AGAIN if (which, True) in self._number_errors_logged else READ_WAIT)
        exp = self.expected[which]
        if val is None or (exp is not None and val < exp):
            self.number_error(which, val, exp)
            val = exp
        self._set_resource(which, val)
        return val

    def wait_result(self, which, expected, settled_ok, timeout=SERVER_TIMEOUT, before=None, first_frame=None, away=None,
                    open_again=None, proven=None):
        """Returns (status, image, value). Settled = shop screen, no motion and settled_ok(image).
          'ok'        value == expected on 3 frames in a row, or 3 settled frames when expected is unknown
          'mismatch'  another stable value for MISMATCH_AFTER seconds; a value in (expected, before] does not count, the server
                      has not deducted yet or the game counter is still running
          'unread'    settled for UNREAD_AFTER seconds without a readable number
          'popup'     open_again(image): the confirmed popup is clearly back, the game ignored the tap
          'timeout' / 'connection'  no settled result in time; 'connection' if the game reported a lost connection
        A covered shop or lost connection waits like keep_waiting and never taps Refresh / Buy again. When the shop is back it
        gets the full `timeout`, but the whole wait stays within UNKNOWN_WAIT of the first Confirm (`away`), lost connection
        excluded. proven(image): evidence that accepts the result although the number differs from expected.
        """
        prev = None
        vals = []
        last = None
        since = None
        read_any = False
        away = away or Away(self.game_time, after_confirm=True)
        started = self.game_time()
        deadline = started + timeout
        img = None
        state = 'none'
        while self.game_time() < deadline and (away.loss is not None or self.game_time() - away.started < UNKNOWN_WAIT):
            img = self.grab() if first_frame is None else first_frame
            first_frame = None
            small = self._small(img)
            calm = prev is not None and np.abs(small - prev).mean() < STILL_DIFF
            prev = small
            in_shop = (calm or away.loss is not None) and self.vision.is_shop(img)
            if in_shop:
                self.game_in_sight(away)
                self.screen_is('shop')
            state = 'moving' if not calm else 'not the shop' if not in_shop else 'the shop'
            if not (calm and in_shop and settled_ok(img)):
                vals, since, read_any = [], None, False
                if not in_shop and open_again is not None and open_again(img):
                    return 'popup', img, None
                if in_shop or not self.vision.is_shop_covered(img):
                    self.looked(False)
                elif self.keep_waiting(away, img):
                    deadline = self.game_time() + timeout
                else:
                    break
                self.nap(0.05)
                continue
            state = 'the shop with the result'
            now = self.game_time()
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
        self.trace(f'no settled result after {self.game_time() - started:.1f} s: last picture={state}, last number={last}')
        if since is not None and self.game_time() - since > MISMATCH_AFTER:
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
            self.stop_code = 'stop_max_refreshes'
            return t('stop_max_refreshes', n=L.max_refreshes)
        if S.skystone is not None and S.skystone < REFRESH_COST:
            self.stop_code = 'stop_sky_short'
            return t('stop_sky_short')
        caps = {'covenant': L.max_covenant, 'mystic': L.max_mystic, 'friendship': L.max_friendship}
        if self.targets and all(caps[k] and S.bought[k] >= caps[k] for k in self.targets):
            self.stop_code = 'stop_all_bought'
            return t('stop_all_bought')
        return None

    def can_buy(self, key):
        """Returns (may buy, stop reason)."""
        L, S = self.limits, self.stats
        name = ITEMS[key]['name']
        price = ITEMS[key]['price']
        cap = {'covenant': L.max_covenant, 'mystic': L.max_mystic, 'friendship': L.max_friendship}[key]
        if cap and S.bought[key] >= cap:
            return False, None
        if S.gold is not None and S.gold < price:
            self.stop_code = 'buy_gold_short'
            return False, t('buy_gold_short', name=name)
        return True, None

    def ensure_shop(self, timeout=OPEN_SHOP_WAIT):
        img = self.wait_for(self.vision.is_shop, timeout=timeout, interval=0.25)
        if img is None:
            self.trace(f'waited {timeout:.1f} s for the shop')
            raise failure('err_not_shop', path=self.save_debug(self.grab(), 'not_shop'))
        self.screen_is('shop')
        return img

    def need_shop(self, img):
        self.wait_back(img, self.vision.is_shop, False)
        self.screen_is('shop')

    def wait_back(self, img, wanted, before_tap):
        """Raises ShopWasAway when the shop was out of sight, also under the spinner: its list may be a new one."""
        if wanted(img) and (self.spinner_secs == self._spinner_known or not self.vision.is_shop(img)):
            self.looked(False)
            return
        self._list_end = None
        self.diag(img, 'away')
        self.unsettled_since = self.unsettled_since or self.game_time()
        away = Away(self.game_time, started=self.unsettled_since)

        def away_too_long():
            return failure('err_screen_changed' if before_tap else 'err_not_shop', path=self.save_debug(img, 'away_too_long'))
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
            self.screen_is('shop')
            if self.unsettled_since is not None and self.game_time() - self.unsettled_since >= UNKNOWN_WAIT:
                raise away_too_long()
            self.expected = {0: None, 1: None}
            self._spinner_known = self.spinner_secs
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
        now, loss = self.loss_time(), self.loss
        if loss is not None and away.loss is None and loss.is_over():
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
            now = self.loss_time()
            loss = loss or Loss(now, self.game_time)
            loss.tap(now)
        if away.loss is None:
            self._list_end = None
            self.log(t('log_connection_lost' if away.after_confirm else 'log_connection_lost_btn'), 'warn')
            self.diag(img, 'connection_error')
        self.loss = away.loss = loss
        away.was_lost = True

    def keep_waiting(self, away, img):
        covered = self.vision.is_shop_covered(img)
        self.looked(covered or away.loss is not None)
        lost = covered and self.vision.is_connection_error(img)
        if lost:
            confirmed = away.confirm_message()
        else:
            confirmed = False
            if away.loss is None:
                away.message_since = None
        self.screen_is('connection_lost' if confirmed else 'covered' if covered else 'unknown')
        if confirmed:
            self.answer_connection_message(away, img)
        if away.loss is not None:
            over = self.loss_time() - away.loss.since >= CONNECTION_WAIT
        else:
            over = self.game_time() - away.started >= UNKNOWN_WAIT
        if over:
            self.trace(lambda: f'gave up after {self.game_time() - away.started:.1f} s: screen {"covered" if covered else "unknown"}, '
                               f'connection lost={away.was_lost}, {self._diag_buf.still()}')
            if away.was_lost:
                raise self.failure('err_connection', img, 'away_too_long')
        return not over

    def _recover_if_frozen(self, what, cur_img, recovered):
        win, tap_img = getattr(self, 'win', None), getattr(self, '_tap_img', None)
        if win is None or tap_img is None:
            return 'not_frozen', None
        frozen, _ = is_picture_frozen(win, tap_img, cur_img)
        if not frozen:
            return 'not_frozen', None
        if recovered:
            raise failure('err_picture_frozen', secs=f'{FROZEN_WAIT:.0f}',
                          path=self.save_debug(cur_img, 'picture_frozen'))
        resumed, img, _ = recover_frozen_capture(
            win, tap_img, self.auto_restore, self.grab, self.sleep, self.game_time,
            self.trace, self.log, t('log_auto_woke'), what=what, check_stop=self.check_stop)
        if not resumed:
            raise failure('err_picture_frozen', secs=f'{FROZEN_WAIT:.0f}',
                          path=self.save_debug(img, 'picture_frozen'))
        return 'resumed', img

    def tap_until(self, point, done, offered, same, check, step, before_tap=None, away=None, taps=None, img=None, fresh=False,
                  stop_blocks=False):
        away, taps = away or Away(self.game_time), taps or Taps()
        button, popup = BUTTONS.get(point, BUY_BUTTON)
        if not taps.count:
            self._try = 1
            if self.click(*point, check=check, before_tap=before_tap, fresh=fresh, stop_blocks=stop_blocks) is False:
                self.held_back(button, STOP_OR_TIME)
                return None
            taps.count = 1
            self.unproven = step == 'confirm'
            taps.first = taps.offered_since = away.started = self.game_time()
            if fresh and taps.settled is not None and not check(taps.settled):
                # The button settled under a cover: no later picture would match it, so no retap would ever go out.
                taps.settled = self._tap_img
        at_least = SERVER_TIMEOUT if step == 'confirm' else TAPS * ANSWER_WAIT

        def unanswered():
            nonlocal img
            img = self.grab()
            if done(img) or self.game_time() - self.answer_from < ANSWER_WAIT:
                return False
            if not offered(img):
                self.held_back(button, 'the button is not in sight')
                return False
            changed = not same(img)
            taps.refused = changed or step != 'cancel' and not self.may_go_on()
            if taps.refused:
                self.held_back(button, STOP_OR_TIME if not changed else
                               'the row is no longer for sale' if step == 'open' else 'the popup or the balance changed')
            return not taps.refused
        while True:
            if img is None:
                img = self.grab()
            closed = done(img)
            looked = self.game_time()
            seen = closed or offered(img)
            looked = self.game_time() - looked
            now = self.game_time()
            if seen:
                self.game_in_sight(away)
                if closed:
                    taps.missed_since = taps.missed_since or now
                    if step != 'confirm':
                        self.screen_is(popup if step == 'open' else 'popup_closed')
                    return img
                self.screen_is('shop' if step == 'open' else popup)
                if taps.missed_since is not None and now - taps.missed_since >= BUTTON_GONE:
                    taps.offered_since = now
                taps.missed_since = None
                if self.answer_from > taps.offered_since and now - away.started >= UNKNOWN_WAIT:
                    return None
                if self.waited(taps.offered_since) >= ANSWER_WAIT:
                    if taps.unanswered < taps.count:
                        taps.unanswered = taps.count
                        self.trace(lambda: f'no answer to {button} in {now - taps.offered_since:.1f} s, '
                                           f'try {taps.count}/{TAPS}, {self._diag_buf.still()}')
                        state, fresh = self._recover_if_frozen(button, img, getattr(taps, 'recovered', False))
                        if state == 'resumed':
                            taps.recovered = True
                            img = fresh
                            if done(img):
                                if step != 'confirm':
                                    self.screen_is(popup if step == 'open' else 'popup_closed')
                                return img
                            taps.offered_since = self.game_time()
                            continue
                    if taps.count < TAPS and not (taps.refused and step == 'confirm'):
                        taps.refused = False
                        self._try = taps.count + 1
                        if self.click(*point, before_tap=unanswered, stop_blocks=step != 'cancel') is not False:
                            taps.count += 1
                            taps.offered_since = away.started = self.game_time()
                            img = None
                            continue
                        if not taps.refused:
                            continue
                    give_up = taps.refused and step == 'open' and (away.was_lost or not self.may_go_on())
                    if give_up or now - taps.first >= at_least:
                        if step == 'open' and away.was_lost:
                            raise ShopWasAway()
                        self.trace(lambda: f'gave up on {button} {now - taps.first:.1f} s after the first tap: '
                                           f'{self._screen} still in sight, {self._diag_buf.still()}')
                        return None
            else:
                taps.missed_since = taps.missed_since or now
                if self.stopping and step == 'open':
                    raise StopRequested()
                if self.stopping and step == 'cancel' and now - taps.missed_since >= BUTTON_GONE:
                    return None
                if not self.keep_waiting(away, img):
                    return None
            self.nap(max(0.0, 0.05 - looked))
            img = None

    def may_go_on(self):
        return not self.stopping and not self.time_up()

    def hold_after_stop(self):
        if self.stopping:
            raise StopRequested()

    def leave_if_asked(self):
        if self.stopping:
            raise StopRequested()
        self.check_time_limit()

    def click_until(self, point, cond, same=lambda img: True):
        img = self.tap_until(point, cond, self.vision.is_shop, same, self.vision.is_shop, 'open')
        if img is not None:
            self.popup_seen_at = self.game_time()
        return img

    def wait_settled(self, point, timeout=SETTLE_WAIT, interval=0.05, first_frame=None, not_before=0.0):
        region = self._button_area(point)
        prev = img = None
        prev_at = still_since = None
        calm = 0
        deadline = self.game_time() + timeout
        while self.game_time() < deadline:
            slow = getattr(self, 'adb', False) and getattr(self, '_grab_secs', 0.0) >= interval
            if first_frame is None and prev is not None and slow and not_before > 0:
                rem = not_before - self.game_time()
                if 0 < rem < getattr(self, '_grab_secs', 0.0):
                    time.sleep(rem)
            at = self.game_time()
            img = self.grab() if first_frame is None else first_frame
            first_frame = None
            cur = img[region].astype(np.int16)
            if prev is not None and np.abs(cur - prev).mean() < 1.0:
                if calm == 0:
                    still_since = prev_at
                calm += 1
                slow = getattr(self, 'adb', False) and getattr(self, '_grab_secs', 0.0) >= interval
                settled = calm >= 3 or (slow and still_since is not None and at - still_since >= 3 * interval)
                if settled and at >= not_before:
                    return img
            else:
                calm = 0
                still_since = None
            prev, prev_at = cur, at
            self.nap(interval)
        self.trace(f'{BUTTONS[point][0]} button still moving after {timeout:.1f} s')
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
                    taps=None, fresh=False, stop_blocks=False):
        """Returns (state, frame). state: True closed, False still open, None never tapped, 'lost' when the connection stayed lost
        longer than CONNECTION_WAIT after Confirm.
        check(image): must still hold after waiting for the real mouse and before every retap (default is_popup).
        before_tap(), stop_blocks (see click()): only guard the first tap; False or Stop: no tap.
        fresh, spends: check must also hold on a new picture right before the first tap. A failed check waits (ready()) and
        never returns None: the callers answer None with a Cancel.
        spends (Confirm): retap only while gold / Skystone are unchanged, Stop is not pressed and time is left.
        Cancel: once Stop is pressed and the button is no longer clear, do not wait on.
        taps: when the popup comes back in wait_result, call again with the old `taps` so the tap count and clock go on.
        """
        taps = taps or Taps()
        if not taps.count:
            # A popup still opening can give a reference picture that no later one matches: then no Confirm is ever repeated.
            not_before = self.popup_seen_at + CONFIRM_AFTER_SEEN if spends else 0.0
            taps.settled = self.wait_settled(confirm_point, first_frame=first_frame, not_before=not_before)
            first_frame = None
            if before_tap is not None and not before_tap():
                self.held_back(BUTTONS[confirm_point][0], STOP_OR_TIME)
                return None, None
        check = check or is_popup

        lost = self.vision.is_connection_error

        def closed(im):
            return not is_popup(im) and not lost(im)

        def offered(im):
            if taps.settled is not None:
                taps.diff = self._button_diff(im, taps.settled, confirm_point)
                if taps.diff > BUTTON_DIFF:
                    return False
            if lost(im):
                return False
            taps.matched_at = self.game_time()
            return True

        def same(im):
            return taps.settled is not None and check(im) and (not spends or self._same_balance(im, taps.settled))
        taps.open_again = lambda im: offered(im) and is_popup(im)
        try:
            img = self.tap_until(confirm_point, closed, offered, same, check, 'confirm' if spends else 'cancel',
                                 before_tap=before_tap, away=away, taps=taps, img=first_frame, fresh=fresh or spends,
                                 stop_blocks=stop_blocks)
        except ShopWasAway:
            if spends:
                raise
            return True, None
        except ConnectionLost:
            if not self.unproven:
                raise
            return 'lost', None
        if spends and img is None and taps.count and taps.settled is not None and taps.diff > BUTTON_DIFF:
            self.save_debug(taps.settled, 'confirm_reference')
            self.trace(lambda: f'tap {BUTTONS[confirm_point][0]} held back: button differs from the reference by '
                               f'{taps.diff:.1f} (limit {BUTTON_DIFF}), ' +
                               (f'last matched {taps.matched_at - taps.first:.1f} s after the first tap'
                                if taps.matched_at else 'never matched'))
        return (None if not taps.count else img is not None), img

    def clear_shop(self, img):
        """Returns a shop picture without a notification over it. A notification hides the last row: its Buy button then
        looks sold and the end of the list is not recognised."""
        self.need_shop(img)
        if getattr(self, 'adb', False) or not self.vision.has_notice(img):
            self._notice_stays = False
            return img
        if self._notice_stays:
            return img
        self.log(t('log_notice'))
        started = self.game_time()
        while self.vision.has_notice(img) and self.vision.is_shop(img):
            self.check_stop()
            if self.game_time() - started >= NOTICE_WAIT:
                self._notice_stays = True
                break
            self.nap(0.05)
            img = self.grab()
        self.trace(f'notification over the game: waited {self.game_time() - started:.1f} s, still there={self._notice_stays}')
        if not self._notice_stays:
            img = self.wait_stable()
        self.need_shop(img)
        return img

    def scroll_list(self, to_top, on_arrive=None, img=None):
        """Rows are ~109 px apart but the scroll range is ~162 px, so a list scrolled by half a row can look like the end.
        Steam: always confirm by scrolling once more; at the end nothing moves.
        ADB: one swipe (up to ~300 px) is longer than the range, so no confirming swipe after the bot's own swipe or a
        refresh (self._list_end). When unsure (start, after a pause, no `img`) still swipe once: a list off by exactly one row looks like an
        end and a row would be missed. The bot's own swipe in this call is trusted even if the real mouse moved since,
        otherwise a restless mouse means endless swipes.
        on_arrive(image) -> new image: called as soon as the end seems reached, before confirming, to buy at once; if the list
        is no longer at the end afterwards, swipe and scan again.
        """
        want = 'top' if to_top else 'bottom'
        notches = 6 if to_top else -6
        if img is None:
            self._list_end = None
            img = self.wait_stable()
        swiped = False
        scroll_recovered = False
        for attempt in range(SCROLL_TRIES):
            img = self.clear_shop(img)
            seen = self.vision.list_position(img)
            if seen == want and (not self.adb or swiped or self._list_end == want):
                if on_arrive:
                    img = on_arrive(img)
                if self.adb or self._list_end == want:
                    if self.stopping or self.vision.list_position(img) == want:
                        return img
                    self._list_end, swiped = None, False
                    continue
                ref = self._small(img)
                before_scroll = img
                self.wheel(*LIST_POINT, 3 if to_top else -3)
                self.sleep(SCROLL_SETTLE)
                nxt = self.wait_stable()
                if is_picture_frozen(self.win, before_scroll, nxt)[0]:
                    if scroll_recovered:
                        raise failure('err_picture_frozen', secs=f'{FROZEN_WAIT:.0f}',
                                      path=self.save_debug(nxt, 'picture_frozen'))
                    resumed, fresh, _ = recover_frozen_capture(
                        self.win, before_scroll, self.auto_restore, self.grab, self.sleep, self.game_time,
                        self.trace, self.log, t('log_auto_woke'), what='scroll', check_stop=self.check_stop)
                    if not resumed:
                        raise failure('err_picture_frozen', secs=f'{FROZEN_WAIT:.0f}',
                                      path=self.save_debug(fresh, 'picture_frozen'))
                    scroll_recovered, img = True, fresh
                    continue
                if np.abs(self._small(nxt) - ref).mean() < STILL_DIFF and self.vision.list_position(nxt) == want:
                    return nxt
                img = nxt
                continue
            if self.adb or attempt:
                extra = ''
                if self.adb and swiped and seen != want:
                    coins_fn = getattr(self.vision, '_coins', None)
                    if coins_fn is not None:
                        try:
                            ys = sorted(int(c[1]) for c in coins_fn(img))
                            extra = f' coins={ys}'
                        except Exception:
                            pass
                self.trace(f'swipe to the {want} try {attempt + 1}/{SCROLL_TRIES} (list looked: {seen}{extra})')
            ready_now = True
            if self.adb and swiped:
                self._sleep_delay()
                self.ready(self.vision.is_shop, fresh=True)
                fresh = self._picture
                if self.vision.list_position(fresh) == want:
                    img = fresh
                    if on_arrive:
                        img = on_arrive(img)
                    if self.stopping or self.vision.list_position(img) == want:
                        return img
                    self._list_end, swiped = None, False
                    continue
                ready_now = False
            before_scroll = img
            if attempt < 4:
                self.wheel(*LIST_POINT, notches, ready=ready_now)
            else:
                self.drag(LIST_POINT[0], *((149, 477) if to_top else (477, 149)), ready=ready_now)
            if self.adb:
                self._list_end, swiped = want, True
            else:
                self.sleep(SCROLL_SETTLE)
            img = self.wait_stable(want=want if self.adb else None)
            if is_picture_frozen(self.win, before_scroll, img)[0]:
                if scroll_recovered:
                    raise failure('err_picture_frozen', secs=f'{FROZEN_WAIT:.0f}',
                                  path=self.save_debug(img, 'picture_frozen'))
                resumed, fresh, _ = recover_frozen_capture(
                    self.win, before_scroll, self.auto_restore, self.grab, self.sleep, self.game_time,
                    self.trace, self.log, t('log_auto_woke'), what='scroll', check_stop=self.check_stop)
                if not resumed:
                    raise failure('err_picture_frozen', secs=f'{FROZEN_WAIT:.0f}',
                                  path=self.save_debug(fresh, 'picture_frozen'))
                scroll_recovered, img = True, fresh
                continue
        path = self.save_debug(img, f'scroll_{want}_failed')
        raise failure('err_scroll_top' if to_top else 'err_scroll_bottom', path=path)

    def scan_and_buy(self, img, list_end, bought_in_round=None):
        """An item blocked by a limit is skipped, others are still bought. Returns (latest image, stop reason or None)."""
        blocked = set()
        bought_rows = []
        stop = None
        for _ in range(6):
            if self.stopping:
                return img, stop
            img = self.clear_shop(img)
            todo = None
            for key in self.targets:
                if key in blocked:
                    continue
                hits, img = self.available_rows(img, key, bought_rows, bought_in_round or ())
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
            if bought_in_round is not None:
                bought_in_round.add(todo[0])
            img = self.wait_restored(before, img, todo[1], bought_rows)
        return img, stop

    def row_states(self, img):
        """Returns {Buy button y: in stock} for every visible row."""
        out = {}
        for _, _, y in self.vision.find_all(img, self.vision.coin, COIN_REGION, 0.7, limit=8):
            by = y + COIN_TO_BUY
            if by + 12 < BASE_H:
                out[by] = self.vision.buy_available(img, by)
        return out

    def available_rows(self, img, key, bought_rows=(), bought_in_round=()):
        """Returns ([(score, Buy y)] of in-stock `key` rows, latest image). A row looking sold that the tool did not buy
        is rechecked for SOLD_RECHECK s: one frame may catch a dimmed / covered Buy button."""
        hits = self.vision.find_item(img, key)
        rows = [(s, by) for s, by, ok in hits if ok]
        doubtful = [by for _, by, ok in hits if not ok and all(abs(by - b) > 8 for b in bought_rows)]
        if rows or not doubtful or key in bought_in_round:
            return rows, img
        deadline = self.game_time() + SOLD_RECHECK
        while self.game_time() < deadline and not self.stopping:
            self.nap(0.05)
            img = self.grab()
            rows = [(s, by) for s, by, ok in self.vision.find_item(img, key) if ok]
            if rows:
                self.trace(f'{key}: Buy at y={doubtful} looked sold, available again on a newer frame')
                self.diag(img, f'{key}_available_again')
                return rows, img
        self.need_shop(img)
        self.trace(f'{key}: Buy at y={doubtful} stays grey, taken as sold')
        return [], img

    def wait_restored(self, before, img, by, bought=(), timeout=None):
        """Waits until the other rows look as before (Buy state, item icons): buy effects make in-stock rows look sold.
        Per icon, not the column (a light streak changes it): streak <= 4.2, normal <= 8.5, other / covered >= 37.
        `bought`: Buy y of rows bought earlier in this scan, skipped: their icons may still be fading to grey."""
        if timeout is None:
            timeout = POST_BUY_SETTLE_ADB if getattr(self, 'adb', False) else POST_BUY_SETTLE
        skip = [by, *bought]

        def other(buy_y):
            return all(abs(buy_y - b) > 8 for b in skip)
        expect = {y: ok for y, ok in self.row_states(before).items() if other(y)}
        ref = {y: icon for y, icon in self.vision.row_icons(before).items() if other(y + COIN_TO_BUY)}
        start = self.game_time()
        while True:
            changed = [y for y, ok in expect.items() if self.vision.buy_available(img, y) != ok]
            covered = self.vision.icons_changed(ref, self.vision.row_icons(img))
            if not changed and not covered:
                waited = self.game_time() - start
                if waited > 0.01:
                    self.trace(f'list back to normal {waited:.2f}s after buying (rows at y={by})')
                    self.diag(img, 'after_buy_back_to_normal')
                return img
            if self.game_time() - start > timeout:
                path = self.save_debug(img, 'after_buy')
                self.trace(f'list not back to normal {timeout:.1f}s after buying: Buy changed at {changed}, '
                           f'icons covered={covered} ({os.path.basename(path)})')
                return img
            self.nap(0.05)
            img = self.grab()

    def buy(self, key, by, score, list_end):
        self.check_time_limit()
        name = ITEMS[key]['name']
        price = ITEMS[key]['price']
        gold_before = self.stats.gold
        self.trace(f'found {name} at y={by}: match {score:.2f} (limit {ITEM_THRESHOLD:.2f})')

        def same_row(im):
            return any(ok and abs(y - by) <= 8 for _, y, ok in self.vision.find_item(im, key))

        popup = self.click_until((BUY_BTN_X, by), self.vision.is_buy_popup, same=same_row)
        if popup is None:
            self.leave_if_asked()
            last = self.grab()
            self.trace(lambda: f'{name} rows now (match, y, for sale): '
                               f'{[(round(s, 2), y, bool(ok)) for s, y, ok in self.vision.find_item(last, key)]}')
            path = self.save_debug(last, 'buy_no_popup')
            raise failure('err_no_buy_popup', path=path)

        item_score = self.vision.popup_item_score(popup, key)
        deadline = self.game_time() + POPUP_RECHECK
        while item_score < POPUP_ITEM_THRESHOLD and self.game_time() < deadline:
            self.nap(0.05)
            im = self.grab()
            if self.vision.is_buy_popup(im):
                popup, item_score = im, self.vision.popup_item_score(im, key)
                if item_score >= POPUP_ITEM_THRESHOLD:
                    self.trace(f'buy popup: {name} matched {item_score:.2f} once the popup finished opening')

        def cancel_wrong_item(im, score, **how):
            self.trace(f'buy popup: match {score:.2f} with {name} (limit {POPUP_ITEM_THRESHOLD:.2f})')
            path = self.save_debug(im, 'buy_wrong_item')
            closed, _ = self.close_popup(BUY_CANCEL, self.vision.is_buy_popup, **how)
            return failure('err_wrong_item' if closed else 'err_wrong_item_open', name=name, score=score, path=path)
        if item_score < POPUP_ITEM_THRESHOLD:
            raise cancel_wrong_item(popup, item_score)

        self.diag(popup, f'buy_{key}_popup')
        away, taps = Away(self.game_time, after_confirm=True), Taps()
        wrong_since = None

        def cancel_in_sight(im):
            return (self.vision.is_buy_popup(im) and taps.settled is not None
                    and self._button_diff(im, taps.settled, BUY_CANCEL) <= BUTTON_DIFF)

        def same_popup(im):
            """Before the first Confirm, raises WrongItem once another item stays for POPUP_RECHECK with Cancel in sight: a
            fading or covered popup can also miss the match."""
            nonlocal wrong_since
            score = self.vision.popup_item_score(im, key) if self.vision.is_buy_popup_clear(im) else None
            same = score is not None and score >= POPUP_ITEM_THRESHOLD
            if same or score is None or taps.count or not cancel_in_sight(im):
                wrong_since = None
                return same
            wrong_since = wrong_since or self.game_time()
            if self.game_time() - wrong_since >= POPUP_RECHECK:
                raise WrongItem(im, score)
            return False

        def press(img):
            closed, after_popup = self.close_popup(BUY_CONFIRM, self.vision.is_buy_popup, check=same_popup,
                                                  before_tap=lambda: not self.time_up(), first_frame=img, spends=True,
                                                  away=away, taps=taps)
            if closed is False:
                raise failure('err_buy_popup_stuck', taps=TAPS)
            return closed, after_popup

        try:
            closed, after_popup = press(popup)
        except WrongItem as e:
            raise cancel_wrong_item(*e.args, check=cancel_in_sight, first_frame=e.args[0], fresh=True) from None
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
        """views: {'top': img, 'bottom': img} of the current list, used to recognise the new one.
        self.stats.skystone must have just been read (baseline) before the call."""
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
            raise failure('err_no_refresh_popup', path=path)
        if self.stopping:
            self.close_popup(REFRESH_CANCEL, self.vision.is_refresh_popup)
            self.log(t('log_refresh_cancelled'), 'warn')
            raise StopRequested()
        away, taps = Away(self.game_time, after_confirm=True), Taps()

        def press(img):
            closed, after_popup = self.close_popup(REFRESH_CONFIRM, self.vision.is_refresh_popup,
                                                   check=self.vision.is_refresh_popup_clear, before_tap=self.may_go_on,
                                                   first_frame=img, spends=True, away=away, taps=taps, stop_blocks=True)
            if closed is False:
                path = self.save_debug(self.grab(), 'refresh_popup_stuck')
                raise failure('err_refresh_popup_stuck', taps=TAPS, path=path)
            self._list_end = 'top' if self.pointer_watched() else None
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
        """kind: 'buy' / 'refresh'; which: 0 gold, 1 Skystone. Stops if no sold row / new list shows up; a wrong or
        unreadable number is a number_error and the expected value is used. If the popup reappears, `press(img)`
        continues with the same `taps`. Returns the last image."""
        img = first_frame
        started = time.perf_counter()
        status, after = 'interrupted', None
        try:
            while True:
                if closed == 'lost':
                    status, img, after = 'connection', self._picture, None
                else:
                    status, img, after = self.wait_result(which, expected, settled_ok, before=before, first_frame=img,
                                                          away=away, open_again=taps and taps.open_again, proven=proven)
                if status != 'popup':
                    break
                closed, img = press(img)
        except ConnectionLost:
            status, img = 'connection', self._picture
        finally:
            self.unproven, self._spinner_known = False, self.spinner_secs
            proof = ('not proven' if status not in ('ok', 'mismatch', 'unread') else
                     'number' if after is not None and after == expected else 'sold row' if kind == 'buy' else 'new list')
            self.trace(f'{tag}: status={status} {"gold" if which == 0 else "Skystone"} before={before} after={after} '
                       f'expected={expected} proof={proof} taps={taps.count if taps else 0} '
                       f'ms={(time.perf_counter() - started) * 1000:.0f}')
        self.diag(img, f'{tag}_result_{status}')
        if status in ('timeout', 'connection'):
            path = self.save_debug(self._picture if img is None else img, f'{kind}_unverified')
            code = f'err_{kind}_unverified'
            msg = t(code, before=_fmt(before), after=_fmt(after), expected=_fmt(expected), path=path, **names)
            raise failure('err_connection', detail=msg) if status == 'connection' else BotError(msg, code)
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
        error = crash = None
        reason, code = t('stop_user'), 'stop_user'
        self.prune_pictures()
        self._screen_at = time.perf_counter()
        self.trace(lambda: f'window={self.win.content_width()}px diagnostics={self.diagnostics} '
                           f'methods={getattr(self.win, "methods", None)}')
        keep_awake(True)
        try:
            if not self.targets:
                raise failure('err_no_targets')
            prepare_emulator(self.win, self.auto_restore, self.log, t, restore_emulator, 'log_restored',
                             trace_fn=self.trace)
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
                    bought_in_round = set()
                    for to_top in (True, False):
                        if self.stopping:
                            break
                        self.check_time_limit()
                        reasons = []

                        def scan(im, list_end='top' if to_top else 'bottom'):
                            im, r = self.scan_and_buy(im, list_end, bought_in_round)
                            reasons.append(r)
                            return im

                        img = self.scroll_list(to_top, on_arrive=scan, img=img)
                        views['top' if to_top else 'bottom'] = img
                        stop_reason = stop_reason or next((r for r in reasons if r), None)
                    if stop_reason:
                        reason, code = stop_reason, self.stop_code
                        break
                    if self.stopping:
                        break
                    if self.pause_point():
                        img = None
                        continue
                    self.baseline(1, img)
                    stop_reason = self.limit_before_refresh()
                    if stop_reason:
                        reason, code = stop_reason, self.stop_code
                        break
                    img = self.refresh(views)
                except ShopWasAway:
                    img = None
        except ShopTimeUp:
            reason, code = t('stop_shop_time_up'), 'stop_shop_time_up'
        except StopRequested:
            pass
        except BotError as e:
            reason, code = t('err_prefix', e=e), e.code
            self.failed = True
            error = e
        except Exception as e:
            reason, code = t('err_unexpected', e=repr(e)), type(e).__name__
            self.failed = True
            crash = e
        if self.failed:
            if self._picture is not None and time.perf_counter() - self._described_at > 1.0:
                self.trace_picture(self._picture, 'last_picture')
            self.dump_recent()
        self.stats.end = time.time()
        keep_awake(False)
        S = self.stats
        try:
            secs = int(S.elapsed())
            self.log(t('log_summary', refresh=S.refreshes, sky=S.skystone_spent, gold=S.gold_spent,
                       cov=S.bought['covenant'], mys=S.bought['mystic'], fp=S.bought['friendship'],
                       time=f'{secs // 60}:{secs % 60:02d}'))
            self.log(error or reason, 'error' if self.failed else 'done')
            if error is not None:
                self.trace_stop(error)
            if crash is not None:
                self.trace_crash(crash)
            self.write_history(reason)
        except Exception as e:
            self.log(t('err_history', e=e), 'error')
        finally:
            self.trace_end('failed' if self.failed else 'stopped' if code == 'stop_user' else 'done', code, S.elapsed(),
                           refreshes=S.refreshes, **S.bought, skystone_spent=S.skystone_spent, gold_spent=S.gold_spent,
                           skystone=S.skystone, gold=S.gold, number_errors=S.number_errors)
            self._on_finish(reason)
        if crash is not None:
            self._on_crash(crash)

    def write_history(self, reason):
        """If history.csv is locked (open in Excel), the row goes to HISTORY_PENDING and is merged on the next write."""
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
    """Returns (rows, is UTF-8). A file re-saved by Excel as ANSI is read with the Windows ANSI code page."""
    with open(path, 'rb') as f:
        raw = f.read()
    try:
        text, utf8 = raw.decode('utf-8-sig'), True
    except UnicodeDecodeError:
        text, utf8 = raw.decode('mbcs', errors='replace'), False
    return list(csv.reader(io.StringIO(text, newline=''))), utf8


def _append_history(path, header, rows):
    """An old file (no Friendship column, or ANSI from Excel) is rewritten whole as UTF-8 through a temp file.
    Raises PermissionError if the file is locked."""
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
    """Rows of logs/history.csv, newest first: [start, minutes, refresh, Skystone, gold, Covenant, Mystic,
    Friendship, stop reason]. Old files leave Friendship empty. `limit=None`: all rows."""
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
    return [os.path.join(LOGS, name) for name in ('history.csv', HISTORY_PENDING)]


def snapshot_history():
    """Returns {path: bytes, None if the file is missing} for history_files(), used to undo a delete."""
    out = {}
    for path in history_files():
        try:
            with open(path, 'rb') as f:
                out[path] = f.read()
        except FileNotFoundError:
            out[path] = None
    return out


def _write_bytes(path, data):
    """Writes through a temp file and os.replace; data None deletes the file. PermissionError if locked."""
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
    """All or nothing: if one file is locked, restores those already written and raises PermissionError."""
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
    """Each given row removes exactly one matching line, newest first. Returns (before, after, removed count);
    before / after are snapshots for restore_history. PermissionError if a file is locked: nothing is changed."""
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
    """Restores `before` only if the files still equal `after` (no new run, no manual edit). Returns True if undone;
    PermissionError if a file is locked."""
    if snapshot_history() != after:
        return False
    _write_snapshot(after, before)
    return True


def scan_once(window: GameWindow, auto_restore=False, log=None):
    """Dry scan of both list halves: only scrolls, never taps a button. Returns a text report, saves marked images.
    wait_user=False: a test scan has no Stop button, so a window problem is reported at once, not waited on."""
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
        return (t('scan_small', min=MIN_CONTENT_W, min_h=MIN_CONTENT_H) if width and not window.minimized() else
                t('scan_minimized'))
    bot = ShopBot(window, Limits(), {k: True for k in ITEMS}, auto_restore=auto_restore, log=log or (lambda *a: None),
                  wait_user=False, diagnostics=False)
    bot.logfile = os.devnull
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
        for key in v.items:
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
    kind = getattr(e, 'kind', None)
    if kind == 'wait_minimized':
        return t('scan_minimized')
    if kind == 'wait_offscreen':
        return t('scan_offscreen')
    if kind == 'wait_small':
        return t('scan_small', min=MIN_CONTENT_W, min_h=MIN_CONTENT_H)
    return str(e)


def _fmt(n):
    return '?' if n is None else f'{n:,}'
