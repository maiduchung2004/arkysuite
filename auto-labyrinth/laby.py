"""Auto Labyrinth - engine tự đi Labyrinth của Epic Seven (Steam và giả lập Android qua ADB).

Bản phát hành đầu (specs/pc/AUTO_LABYRINTH.md §0, chốt 19/12): chỉ Tirel Castle in Chaos, Area 1 (Hall of Silence), theo
tuyến Follow guide (routes.py), nhãn "Work in progress".
- Bắt đầu ở màn chọn Area (Select Team) hoặc màn xếp đội (Start); đọc tên mê cung + tên Area bằng Windows OCR, sai thì
  dừng trước mọi cú bấm. Popup Auto Assign: không bấm gì, chờ người chơi tự xếp đội.
- Trong mê cung: bật Auto, để game tự đi; chỉ ra tay ở ngã rẽ: so bộ nút hướng với bước kế của tuyến rồi bấm hướng
  của bước đó. Bộ nút lạ = dừng. Bước nói chuyện (Aither): bấm bong bóng "...", không mở hội thoại thì đi tiếp.
- Trận đánh: Auto luôn bật. Cảnh truyện: Skip rồi Confirm. Skip Tutorial: bấm; popup xác nhận lạ thì chờ rồi dừng.
- Hết tuyến: trận boss -> truyện -> phòng Clear Portal: bấm cổng -> Stop Exploring -> CLEAR (phải có dấu tích
  "Clear Area 1") -> MVP Confirm -> màn chọn Area thì xong.
- Thua lần đầu (nút Retry có ô "Free"): Retry, Confirm chỉ khi popup còn chữ "Free"; rồi mở minimap, bấm cột mốc cửa
  ra Area 2 (chỉ khi đã tới: cột mốc trắng), Confirm Waypoint, bấm Clear Portal -> Stop Exploring -> CLEAR -> MVP -> về
  màn chọn Area thì dừng. Cột mốc Area 2 còn xám (chưa tới) / bị nút hướng đè: dừng, không bấm. Retry không có "Free"
  (giá Skystone) hoặc đã Retry một lần: không bao giờ bấm Retry, chỉ bấm Leave.

- Mọi tọa độ tính trên khung chuẩn 960x540 (shared/base_frame.py). Ảnh giả lập rộng hơn 16:9 giữ cao 540; vùng tìm và
  điểm bấm dời theo nhóm neo trái / giữa / phải (shared/base_layout.layout). Steam luôn 16:9 nên không dời.
- Steam: chụp PrintWindow, bấm PostMessage. Giả lập: ADB (EmuWindow); chỉ có bấm, không giữ / kéo / bấm đúp.
- Nguyên tắc an toàn: chỉ bấm khi nhận ra đúng màn hình trên ảnh chụp ngay trước cú bấm; màn hình / popup lạ thì chờ,
  quá giới hạn thì dừng. Thời gian chờ và số lần bấm theo specs/WAITS.md.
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
from dataclasses import asdict, dataclass, field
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
from bot_base import WhiteIcon, prepare_emulator                          # noqa: E402
from steam_window import CONNECTION_TAP, connection_error                 # noqa: E402
from usage_stats import RETRY_COOLDOWN as ACTIVITY_RETRY                  # noqa: E402

from i18n import t                                                        # noqa: E402
import routes                                                             # noqa: E402

ASSETS = os.path.join(ROOT, 'assets')
DATA = os.environ.get('ARKYSUITE_DATA') or os.path.join(
    os.environ.get('LOCALAPPDATA') or os.path.expanduser('~'), 'Arkysuite', 'auto-labyrinth')
LOGS = os.path.join(DATA, 'logs')
CAPTURES = os.path.join(DATA, 'captures')
SETTINGS = os.path.join(DATA, 'settings.json')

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

ANCHORS = {'L': 0, 'C': 1, 'R': 2}
LABYRINTH_TITLE_REGIONS = {'area_select': ((740, 62, 900, 86), 'R'), 'team': ((690, 58, 850, 82), 'R')}
AREA_NAME_REGIONS = {'area_select': ((744, 84, 896, 110), 'R'), 'team': ((690, 88, 800, 111), 'R')}
TITLE_KEY_DIFF = 6.0
SELECT_TEAM_REGION = ((755, 472, 885, 518), 'R')
SELECT_TEAM = ((820, 496), 'R')
TEAM_START_REGION = ((785, 472, 855, 518), 'R')
TEAM_START = ((818, 496), 'R')
TEAM_TITLE_REGION = ((0, 45, 120, 107), 'L')
TEAM_POWER_REGION = ((184, 492, 300, 522), 'L')
TEAM_POWER_DIFF = 2.0
AUTO_ASSIGN_REGION = ((395, 140, 565, 190), 'C')
AUTO_ASSIGN_WAIT = 600.0
SKIP_TUTORIAL_REGION = ((800, 0, BASE_W, 55), 'R')
HUD_POTION_REGION = ((0, 455, 100, BASE_H), 'L')
BATTLE_GLASS_REGION = ((0, 30, 55, 85), 'L')
COMPASS = {'N': (97, 190), 'E': (865, 190), 'W': (97, 380), 'S': (865, 380)}
COMPASS_HALF = 22
COMPASS_PAD = 20
COMPASS_THRESHOLD = 0.6
COMPASS_SPREAD = (8, 8)
MINIMAP_TAP = ((83, 47), 'L')
MORALE_REGION = ((84, 98, 170, 126), 'L')
MORALE_DIGIT_X0 = 40
TENT = ((115, 505), 'L')
NPC_BUBBLE_REGION = ((150, 150, 820, 440), 'C')
NPC_BUBBLE_MATCH = 0.75
NPC_TAP_DX = 40
NPC_TAP_DY = 60
NPC_NAME_REGION = ((255, 86, 440, 106), 'C')
LBL_PORTAL_REGION = ((150, 110, 820, 330), 'C')
LABEL_TAP_DY = 90
LABEL_BOB = 24
PORTAL_WAIT = 6.0
POPUP_TITLE_REGION = ((380, 140, 580, 195), 'C')
POPUP_CANCEL_REGION = ((300, 340, 500, 405), 'C')
POPUP_CANCEL = ((400, 371), 'C')
POPUP_CONFIRM = ((561, 371), 'C')
POPUPS = {'pop_camping': 'camping', 'pop_waypoint': 'waypoint', 'pop_portal': 'portal'}
POP_CONFIRM_REGION = ((505, 348, 620, 394), 'C')
MAP_CLOSE_REGION = ((690, 465, BASE_W, 530), 'R')
MAP_CLOSE = ((817, 497), 'R')
MAP_LABEL_REGION = ((-200, 0, 680, BASE_H), 'C')
MAP_LABEL_MATCH = 0.70
AREA2_PIN_DX, AREA2_PIN_DY = -70, -34
START_PIN_DX, START_PIN_DY = 190, 149
START_PIN_MATCH = 0.70
PIN_SEARCH = 6
PIN_MATCH = 0.8
PIN_BRIGHT = 0.75
MAP_N_BUTTON = ((97, 144), 'L')
PIN_COVER = COMPASS_HALF + 8
TOPBAR_REGION = ((728, 0, 840, 55), 'R')
TOPBAR_AT = ((738, 8), 'R')
TOPBAR_MATCH = 0.8
TOPBAR_WHITE = 185
AUTO_BTN = ((845, 25), 'R')
AUTO_ICON = ((825, 5, 865, 45), 'R')
AUTO_SPIN = 0.03
ENTRY_TOPBAR_WAIT = 6.0
AUTO_CHECK_EVERY = 20.0
BATTLE_AUTO_REGION = ((815, 0, 875, 55), 'R')
BATTLE_AUTO_THRESHOLD = 0.88
BATTLE_AUTO_WHITE = 0.85
BATTLE_AUTO_EVERY = 10.0
BATTLE_AUTO_AGAIN = 1.2
BATTLE_AUTO_STILL = 0.6
BATTLE_AUTO_STILL_FRAMES = 5
BATTLE_AUTO_STILL_GAP = (0.05, 0.15)
BATTLE_AUTO_SLOW_LOOK = 0.45
BATTLE_AUTO_SLOW_GAP = (0.05, 0.40)
BATTLE_AUTO_TAPS = 6
BATTLE_AUTO_SPREAD = (6, 6)
CAMP_BACK_REGION = ((0, 0, 130, 60), 'C')
CAMP_BACK = ((55, 25), 'C')
CAMP_TOPIC_BACK = ((55, 25), 'L')
CAMP_LEFT_REGION = ((380, 475, 580, 520), 'C')
CAMP_BUBBLE_REGION = ((150, 150, 820, 440), 'C')
CAMP_BUBBLE_DY = 45
CAMP_TOPIC_REGION = ((610, 100, 810, 150), 'R')
CAMP_TOPICS = ((710, 192), (710, 298))
TOPIC_ARROW_DY = 49
TOPIC_ARROW_X = (706, 774, 841)
TOPIC_ARROW_MIN = 15
DIALOG_MARK_REGION = ((440, 500, 520, BASE_H), 'C')
DIALOG_TAP = ((480, 470), 'C')
CLEAR_REGION = ((380, 190, 585, 245), 'C')
CLEAR_TAP = ((700, 250), 'C')
MVP_RESULTS_REGION = ((690, 465, 820, 525), 'R')
MVP_CONFIRM = ((876, 495), 'R')
FAILED_REGION = ((540, 95, 700, 140), 'C')
LEAVE_REGION = ((10, 465, 155, 525), 'L')
LEAVE = ((85, 496), 'L')
LEAVE_SPREAD = (12, 6)
RETRY_REGION = ((840, 475, 925, 518), 'R')
RETRY_BOX = ((737, 472, 940, 520), 'R')
RETRY_FREE_REGION = ((755, 478, 830, 514), 'R')
RETRY = ((880, 496), 'R')
RETRY_SPREAD = (15, 8)
RETRY_TITLE_REGION = ((420, 100, 540, 155), 'C')
RETRY_POP_CANCEL_REGION = ((305, 362, 450, 422), 'C')
RETRY_POP_FREE_REGION = ((470, 375, 545, 412), 'C')
RETRY_POP_CONFIRM = ((592, 393), 'C')
RETRY_POP_CONFIRM_SPREAD = (20, 6)
RETRY_POP_CANCEL = ((377, 392), 'C')
RETRY_POP_CANCEL_SPREAD = (10, 6)
TAP_CLOSE_REGION = ((250, 120, 720, 530), 'C')
SKIP_CORNER_REGION = ((636, 0, BASE_W, 90), 'R')
STORY_SPREAD = (8, 6)
SKIP_TEXT_REGION = ((310, 215, 650, 270), 'C')
SKIP_BUTTONS_REGION = ((300, 310, 660, 380), 'C')
SKIP_CONFIRM = ((560, 345), 'C')
CONNECTION_WAIT = 60.0

SCREEN_THRESHOLD = 0.75
COVERED_BRIGHT = 0.7
ANSWER_WAIT = 5.0
TAPS = 3
COVERED_LIMIT = 15.0
TITLE_REREAD = 3.0
ANSWERING_SCREENS = ('skip', 'story_skip', 'tutorial', 'popup', 'tap_close', 'defeat', 'retry_popup', 'map', 'camp_topic',
                     'clear', 'mvp', 'area_select')
TEAM_ENTRY_SCREENS = ('explore', 'battle', 'story_skip', 'skip', 'tutorial', 'tap_close')
SETTLE = {'mvp': 0.8}
SETTLE_DEFAULT = 0.3
GONE_HOLD = 0.75
FADE_WAIT = 1.5
CLEAR_FIRST = 2.1
LOOP_SLEEP = 0.1
BATTLE_SLEEP = 0.8
LONGEST_REST = 1.0
UNKNOWN_LIMIT = 60.0
STATIC_LIMIT = 30.0
STILL_DIFF = 2.0
JUNCTION_STABLE = 0.6
JUNCTION_STABLE_SINGLE = 1.8
JUNCTION_WAIT = 4.0
MOVE_HOLD = 0.4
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
    try:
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


class ConnectionLost(Exception):
    pass


class Finished(Exception):
    """Lượt chạy kết thúc ở màn chọn Area: outcome 'done' (xong tuyến), 'stopped' (thua rồi ra) hoặc 'failed'."""

    def __init__(self, text, outcome='done'):
        super().__init__(text)
        self.outcome = outcome


def _process_image(pid):
    """Read the executable of the window owner; deny unknown/unreadable processes."""
    process = win32api.OpenProcess(0x1000, False, pid)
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
                pass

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
        return pos if under and ctypes.windll.user32.GetAncestor(under, 2) == self.hwnd else None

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
            if not ctypes.windll.user32.PrintWindow(self.hwnd, mem_dc.GetSafeHdc(), 3):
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
        return value if abs(value) <= 50 else None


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


def same_key(a, b, diff=TITLE_KEY_DIFF):
    return (a is not None and b is not None and a.shape == b.shape
            and float(np.abs(a - b).mean()) < diff)


def _title_text_key(text):
    if not isinstance(text, str) or not text.isprintable():
        return None
    return ' '.join(text.replace('’', "'").casefold().split())


_LABYRINTH_TITLES = {_title_text_key(title): key for key, title in LABYRINTH_CHOICES.items()}

class Vision:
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
        self.battle_auto_icon = WhiteIcon(self.t['battle_auto_off'])
        self.morale_reader = MoraleReader(digits)
        self._title_cache = None
        self._area_cache = None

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

    def labyrinth_title_key(self, img, screen):
        spec = LABYRINTH_TITLE_REGIONS.get(screen)
        return None if spec is None else _crop_key(_crop(img, spec))

    def area_key(self, img, screen):
        spec = AREA_NAME_REGIONS.get(screen)
        return None if spec is None else _crop_key(_crop(img, spec))

    def team_power_key(self, img):
        return _crop_key(_crop(img, TEAM_POWER_REGION))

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
        score, white, center = self.battle_auto_icon.locate(img, region(img, BATTLE_AUTO_REGION))
        return center if score >= BATTLE_AUTO_THRESHOLD and white > BATTLE_AUTO_WHITE else None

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
            if bottom > top:
                count += 1
        return count

    def camp_topic(self, img):
        """Tâm chủ đề đầu tiên tăng morale cả 3 nhân vật (đã dời theo neo), hoặc None."""
        topics = [point(img, (p, 'R')) for p in CAMP_TOPICS]
        return next((p for p in topics if self.up_arrows(img, p) == 3), None)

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

    def retry_free(self, img):
        """Màn thua: nút Retry có ô "Free" (không tốn Skystone)."""
        return self._match(img, 'retry_free', RETRY_FREE_REGION)

    def retry_pop_free(self, img):
        """Popup Retry: nút Confirm ghi "Free"."""
        return self._match(img, 'retry_pop_free', RETRY_POP_FREE_REGION)

    def leave_ok(self, img):
        """Màn thua có chữ FAILED và nút Leave sáng, đúng chỗ."""
        return self._match(img, 'defeat_failed', FAILED_REGION) and self._bright_match(img, 'leave_btn', LEAVE_REGION)


@dataclass
class Settings:
    camp: bool = True
    camp_morale: int = -10
    battle_timeout_min: float = 10.0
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
    auto_restore: bool = False
    source: str = ''
    adb_serial: str = ''
    emulator_choice: list = None

    def __post_init__(self):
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


class Shown:
    def __init__(self):
        self.since = self.missed = None

    def look(self, now, seen):
        if self.missed is not None and now - self.missed >= GONE_HOLD:
            self.since = None
        if not seen:
            self.missed = now if self.missed is None else self.missed
            return 0.0
        self.missed = None
        self.since = now if self.since is None else self.since
        return now - self.since


class Stand:
    def __init__(self, screen, now):
        self.screen, self.since, self.missed = screen, now, None
        self.start_over(now)

    def start_over(self, now):
        self.taps, self.at, self.place = 0, now, None

    def tapped(self, now, place=None):
        self.taps, self.at, self.place = self.taps + 1, now, place

    def look(self, now, seen):
        if self.missed is not None and now - self.missed >= GONE_HOLD:
            self.start_over(now)
        if seen:
            self.missed = None
        elif self.missed is None:
            self.missed = now


@dataclass
class StartPressed:
    offer: tuple
    tapped_at: float
    taps: int = 1
    offered: Shown = field(default_factory=Shown)
    covered: Shown = field(default_factory=Shown)
    screen: str | None = None

    def start_over(self, now):
        self.tapped_at, self.offered, self.covered, self.screen = now, Shown(), Shown(), None


class Loss:
    def __init__(self, now):
        self.since = self.tapped_at = self.looked_at = now
        self.clear = 0.0

    def look(self, now, in_sight):
        if in_sight:
            self.clear += min(now - self.looked_at, LONGEST_REST)
        self.looked_at = now


class LabyrinthBot:
    def __init__(self, window, settings: Settings, on_log=None, on_update=None, vision=None, on_activity=None,
                 on_crash=None):
        self.win = window
        self.cfg = settings
        self.vision = vision or Vision()
        self.on_log = on_log or (lambda msg, level: print(msg))
        self.on_update = on_update or (lambda bot: None)
        self._on_activity = on_activity
        self._on_crash = on_crash or (lambda error: None)
        self._activity_next = 0.0
        self._stop = threading.Event()
        self.thread = None
        self.battles = 0
        self.losses = 0
        self.morale = None
        self.steps = 0
        self.camped = False
        self.exiting = False
        self.leaving = False
        self.retry_tapped = False
        self.confirm_taps = 0
        self.confirm_tapped_at = 0.0
        self.question_gone_since = None
        self.retried = False
        self.defeat_since = None
        self.portal_taps, self.portal_tapped_at, self.portal_stood = 0, 0.0, False
        self.way_taps, self.way_tapped_at = 0, 0.0
        self.way_before, self.way_resumed, self.way_unsure = None, False, False
        self.team_selected = False
        self.map_looks = 0
        self.loading = None
        self.stand = Stand(None, 0.0)
        self.in_battle, self.battle_started = False, 0.0
        self.battle_auto_at, self.battle_auto_streak, self.battle_auto_taps = 0.0, 0, 0
        self.assign_since = None
        self.watching = self.disconnected = False
        self.loss = self.message_since = None
        self.pending_move = False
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
        self.started = None
        self._recent = collections.deque(maxlen=RECENT_FRAMES)
        self._recent_at = 0.0
        os.makedirs(LOGS, exist_ok=True)
        self.run_id = f'{datetime.now():%Y%m%d_%H%M%S}'
        self.logfile = os.path.join(LOGS, f'run_{self.run_id}.log')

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

    def _game_time(self):
        return time.time() - self.paused_secs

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
            self.paused_secs += time.time() - self.pause_start
            self.waiting, self.pause_start = False, None
            self.on_update(self)
        self.log(t('log_restored'))
        self._stop.wait(1.0)

    def grab(self):
        img = self.picture()
        if self.watching:
            self.watch_connection(img)
        return img

    def watch_connection(self, img):
        if not self.vision.is_connection_error(img):
            self.message_since = None
            if self.loss:
                known = self.known_screen(img) is not None
                if known or not self.in_battle:
                    self.watch_loss(known or self.assign_since is not None)
            return
        now, loss = self._game_time(), self.loss
        self.message_since = self.message_since or now
        shown = now - self.message_since
        if loss:
            loss.look(now, False)
            loss.clear = 0.0
        if shown < LOOP_SLEEP:
            return
        if loss and now - loss.since > CONNECTION_WAIT:
            self.no_connection(img)
        if not loss or now - loss.tapped_at >= ANSWER_WAIT:
            if not self.click((CONNECTION_TAP, 'C'), self.vision.is_connection_error, t('what_reconnect'), strict=False,
                              look=self.picture):
                self.message_since = None
                return
            self.loss = loss or Loss(self._game_time())
            self.loss.tapped_at = self._game_time()
        elif shown < GONE_HOLD:
            return
        if not self.disconnected:
            self.disconnected = True
            self.log(t('log_connection_lost'), 'warn')
        raise ConnectionLost()

    def watch_loss(self, in_sight):
        self.loss.look(self._game_time(), in_sight)
        if self.loss.clear >= COVERED_LIMIT:
            self.loss = None

    def start_afresh(self):
        now = self._game_time()
        self.stand = Stand(None, now)
        self.portal_taps = self.way_taps = self.map_looks = 0
        self.way_resumed = self.pending_move
        self.unsettled_since = self.camp_empty_since = self.skip_since = None
        self.defeat_since = self.question_gone_since = None
        if self.loading:
            self.loading.start_over(now)

    def picture(self, timeout=15.0):
        deadline = time.time() + timeout
        while True:
            self.check_stop()
            if not self.win.alive():
                raise BotError(t('err_game_closed'))
            if self.win.minimized():
                if self.cfg.auto_restore:
                    if getattr(self.win, 'via_adb', False):
                        restore_emulator(self.win, lambda: self.log(t('log_auto_restored'), 'warn'))
                    else:
                        self.win.restore_no_focus()
                        self._stop.wait(1.0)
                        if not self.win.minimized():
                            self.log(t('log_auto_restored'), 'warn')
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

    def click(self, at, check, what, strict=True, spread=TAP_OFFSET, look=None):
        """Bấm chỉ khi ảnh chụp ngay trước đó vẫn đúng màn hình (`check(ảnh)`). `at`: điểm trên khung chuẩn, hoặc hằng
        (điểm, neo) (dời theo bố cục của chính ảnh vừa chụp)."""
        self.wait_pointer()
        img = (look or self.grab)()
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
        deadline = self._game_time() + timeout
        while True:
            img = self.grab()
            if cond(img):
                return img
            if self._game_time() > deadline:
                return None
            time.sleep(interval)

    def covered_by_window(self, img):
        return self.vision.screen(img) == 'popup' and self.vision.popup(img) == 'other'

    def known_screen(self, img):
        s = None if self.covered_by_window(img) else self.vision.screen(img)
        return None if s == 'connection' else s

    def covered_too_long(self, img):
        if self.covered_by_window(img):
            self.unknown_popup(img)

    def wait_answer(self, offered, answered, overdue=None, unanswered=None, started=None):
        started = started or self._game_time()
        shown, covered = Shown(), Shown()
        while True:
            img = self.grab()
            if answered(img):
                return img
            now = self._game_time()
            here = offered(img)
            if shown.look(now, here) >= ANSWER_WAIT:
                return unanswered and unanswered(img)
            if covered.look(now, not here) >= COVERED_LIMIT:
                return self.covered_too_long(img)
            if now - started >= UNKNOWN_LIMIT:
                return overdue and overdue(img)
            time.sleep(0.1)

    def gone(self, still, hold=GONE_HOLD, tapped_on=None, since=None):
        """Chờ tới khi `still(ảnh)` sai liên tục `hold` giây (hoặc màn hình sang một màn đã biết khác): True; vẫn đúng sau
        ANSWER_WAIT giây: False. `tapped_on`: màn lúc bấm; còn đúng màn đó (popup đang mờ dần) thì không tính là đã sang
        màn khác (chạy thật 19/12). `since`: `still` đã sai từ lúc đó, đúng lại thì False ngay."""
        deadline = since or self._game_time() + ANSWER_WAIT
        while since is not None or self._game_time() < deadline:
            img = self.grab()
            if still(img):
                since = None
            else:
                now = self._game_time()
                since = since or now
                s = self.known_screen(img)
                if s not in (None, 'explore', tapped_on) or now - since >= hold:
                    return True
            time.sleep(0.05)
        return False

    def act(self, at, still, what, spread=TAP_OFFSET, settle=SETTLE_DEFAULT, hold=GONE_HOLD, check=None, on_tap=None):
        """Bấm nút rồi chờ `still` hết đúng; vẫn còn thì bấm lại, tối đa TAPS lần, rồi dừng. `check`: điều kiện của ảnh ngay
        trước mỗi cú bấm (mặc định `still`); `on_tap`: gọi một lần, ngay sau cú bấm đầu tiên thật sự gửi đi.
        Trả về True khi cú bấm đã ăn (màn cũ đã mất)."""
        check = check or still
        seen = {}

        def click_check(img):
            seen['screen'], seen['still'] = self.vision.screen(img), still(img)
            return check(img)

        self.pause(settle)
        taps, tapped_at = 0, 0.0
        while taps < TAPS:
            if self.click(at, click_check, what, strict=False, spread=spread):
                if not taps and on_tap:
                    on_tap()
                taps, tapped_at = taps + 1, self._game_time()
                left = self.gone(still, hold, seen['screen'])
            elif not taps or seen['still']:
                return False
            elif self._game_time() - tapped_at >= UNKNOWN_LIMIT:
                break
            else:
                left = self.gone(still, hold, seen['screen'], since=self._game_time())
            if left:
                return True
            self.trace(f'{what}: still there after {taps} taps')
        raise BotError(t('err_stuck', what=what, n=taps) + t('image', path=self.save_debug(self.grab(), 'stuck')))

    def on_screen(self, name):
        return lambda im: self.vision.screen(im) == name

    def on_other_screen(self, name):
        return lambda im: self.known_screen(im) not in (None, name)

    def on_popup(self, kind):
        return lambda im: self.vision.popup(im) == kind

    def pass_clear(self):
        """CLEAR: chạm cho qua màn. Chữ CLEAR sau Stop Exploring là đủ biết Khu đã xong; dấu tích nhiệm vụ không xét
        (chạy lại Khu đã xong thì nhiệm vụ hiện xám, không có tích; chạy thật 19/12)."""
        is_clear, stand = self.on_screen('clear'), self.stand
        while True:
            left = stand.at + (ANSWER_WAIT if stand.taps else CLEAR_FIRST) - self._game_time()
            if self.wait_for(lambda im: not is_clear(im), left) is not None:
                self.trace(f'CLEAR gone {self._game_time() - stand.since:.2f} s after the first look, {stand.taps} taps')
                return
            if stand.taps >= TAPS or self.stands_too_long():
                self.stop_on_screen('clear', self.grab())
            self.pause(0)
            if self.click(CLEAR_TAP, is_clear, t('what_clear'), strict=False):
                stand.tapped(self._game_time())
                self.trace(f'CLEAR tap {stand.taps} at +{stand.at - stand.since:.2f} s')

    def close_popups(self, img):
        v, stand = self.vision, self.stand
        is_popup = self.on_screen('tap_close')
        at = v.tap_close_point(img) if stand.place else None
        if at and max(abs(a - b) for a, b in zip(at, stand.place)) > 8:
            stand.start_over(self._game_time())
        while True:
            left = stand.at + ANSWER_WAIT - self._game_time()
            if stand.taps and self.wait_for(lambda im: not is_popup(im), left) is not None:
                return
            if stand.taps >= TAPS or self.stands_too_long():
                self.stop_on_screen('tap_close', self.grab())
            self.pause(SETTLE_DEFAULT)
            img = self.grab()
            at = v.tap_close_point(img) if is_popup(img) else None
            if at is None:
                return
            if self.click(at, is_popup, 'Tap to close', strict=False):
                stand.tapped(self._game_time(), at)

    def stands_too_long(self):
        return self._game_time() - self.stand.since > UNKNOWN_LIMIT

    def stop_on_screen(self, screen, img):
        words = {'clear': t('err_clear_stuck'), 'tap_close': t('err_popup_stuck')}
        raise BotError(words.get(screen, t('err_static', secs=f'{UNKNOWN_LIMIT:.0f}'))
                       + t('image', path=self.save_debug(img, f'stuck_{screen}')))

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

    def handle_popup(self, img):
        kind = self.vision.popup(img)
        still = self.on_popup(kind)
        if kind == 'camping' and self.cfg.camp and not self.camped and not self.exiting:
            if self.act(POPUP_CONFIRM, still, 'Confirm', on_tap=lambda: self.log(t('log_camp'))):
                self.camped = True
        elif kind == 'waypoint' and self.exiting and self.pin_tapped and self.vision.waypoint_confirm(img):
            if self.act(POPUP_CONFIRM, still, 'Confirm', check=lambda im: still(im) and self.vision.waypoint_confirm(im),
                        on_tap=lambda: self.log(t('log_waypoint'))):
                self.pin_tapped = False
        elif kind == 'portal' and (self.exiting or self.route.done):
            self.portal_taps = 0
            if self.act(POPUP_CONFIRM, still, 'Stop Exploring', on_tap=lambda: self.log(t('log_portal'))):
                self.left_labyrinth = True
        else:
            if self.wait_for(lambda im: not still(im), FADE_WAIT) is not None:
                return
            self.act(POPUP_CANCEL, still, 'Cancel', on_tap=lambda: self.log(t('log_popup_cancel', kind=kind)))

    def unknown_popup(self, img):
        raise BotError(t('err_unknown_popup') + t('image', path=self.save_debug(img, 'unknown_popup')))

    def no_connection(self, img):
        raise BotError(t('err_connection') + t('image', path=self.save_debug(img, 'connection')))

    def stable_compass(self, options):
        """Chờ các nút hướng giữ nguyên JUNCTION_STABLE giây (1 nút: JUNCTION_STABLE_SINGLE; tối đa JUNCTION_WAIT).
        Trả về (ảnh, nút, ổn định?) mới nhất."""
        v = self.vision
        since = self._game_time()
        deadline = since + JUNCTION_WAIT
        while True:
            self._stop.wait(0.15)
            img = self.grab()
            now = v.compass(img) if v.screen(img) == 'explore' else {}
            if set(now) != set(options):
                options, since = now, self._game_time()
            need = JUNCTION_STABLE_SINGLE if len(options) == 1 else JUNCTION_STABLE
            if options and self._game_time() - since >= need:
                return img, options, True
            if self._game_time() > deadline:
                return img, options, False

    def junction_unsettled(self, img):
        raise BotError(t('err_junction_unsettled', secs=f'{UNKNOWN_LIMIT:.0f}')
                       + t('image', path=self.save_debug(img, 'stuck_junction')))

    def route_unexpected(self, img, ways, expected):
        raise BotError(t('err_route_unexpected', dirs=routes.dirs_text(ways), expected=expected)
                       + t('image', path=self.save_debug(img, 'route_unexpected')))

    def at_junction(self, img, options):
        v, route = self.vision, self.route
        img, options, stable = self.stable_compass(options)
        if not options or not stable:
            self.unsettled_since = self.unsettled_since or self._game_time()
            if self._game_time() - self.unsettled_since > UNKNOWN_LIMIT:
                self.junction_unsettled(img)
            return
        self.unsettled_since = None
        if self.pending_move and not route.done:
            ways = frozenset(options)
            nxt = route.steps[route.index + 1].ways if route.index + 1 < route.total else None
            if ways != route.step.ways and (ways == nxt or (nxt is None and v.portal_label(img) is not None)):
                self.trace(f'route step {route.index + 1}: move confirmed at the next junction')
                self.advance_route()
            elif ways == route.step.ways:
                if self.way_resumed and self.resumed_move(options) is not False:
                    return
                self.pending_move = False
        if route.done:
            self.portal_room(img, options)
            return
        try:
            step = route.check(options)
        except routes.RouteUnexpected as e:
            self.route_unexpected(img, e.ways, routes.dirs_text(e.expected or ()))
        if step.npc and self.npc_checked != route.index:
            self.npc_checked = route.index
            name = v.npc_name(img)
            if name != _title_text_key(step.npc):
                self.trace(f'route step {route.index + 1}: expected NPC {step.npc}, read {name!r}')
        morale = self.read_morale()
        if (self.cfg.camp and not self.camped and morale is not None and morale <= self.cfg.camp_morale
                and self.tent_fails < TAPS and self.tent_at != self.steps):
            self.tap_tent()
            return
        if step.talk:
            bubble = v.npc_bubble(img)
            if route.wants_talk(bubble is not None):
                self.talk(bubble)
                return
            if bubble is not None and not self.talk_warned:
                self.talk_warned = True
                if self.talk_sent:
                    self.log(t('log_npc_no_new_talk', what=step.npc, n=routes.TALK_TRIES))
                else:
                    self.trace(f'{step.npc}: bubble never held still for a tap, going on')
        self.go(step, options, morale)

    def tap_tent(self):
        """Mỗi ngã rẽ một cú bấm nút cắm trại; không hiện popup thì thử lại ở ngã rẽ sau, cả lượt tối đa TAPS lần."""
        in_maze = self.on_screen('explore')
        self.click(TENT, in_maze, t('what_tent'), strict=False, spread=(8, 8))
        img = self.wait_answer(in_maze, self.on_other_screen('explore'))
        if img is not None and self.vision.screen(img) == 'popup':
            return
        self.tent_fails, self.tent_at = self.tent_fails + 1, self.steps
        self.log(t('log_tent_unavailable'), 'warn')

    def skipped_tap(self, what, why):
        """Ảnh ngay trước cú bấm không qua kiểm tra (mục tiêu còn dịch / đã mất): không bấm, không tính một lần bấm, xem lại
        ở vòng sau. Trả về True khi đã bỏ qua liên tục quá UNKNOWN_LIMIT giây cho cùng mục tiêu."""
        self.trace(f'{what}: {why} before the tap, not tapped')
        if self.skip_since is None or self.skip_since[0] != what:
            self.skip_since = (what, self._game_time())
        return self._game_time() - self.skip_since[1] > UNKNOWN_LIMIT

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
                route.talked()
            return
        self.skip_since = None
        self.talk_sent = True
        route.talked()
        self.log(t('log_talk_npc'))
        self.wait_answer(same_bubble, lambda im: self.known_screen(im) is not None and not same_bubble(im))

    def resumed_move(self, options):
        self.way_resumed, self.way_tapped_at = False, self._game_time()
        moved = self.moved(options, self.way_before)
        if moved == 'battle':
            self.way_resumed = self.way_unsure = True
        elif moved:
            self.advance_route()
        self.trace(f'direction tapped before the connection was lost: moved {moved}')
        return moved

    def go(self, step, options, before):
        """Bấm hướng của bước tuyến; bước chỉ tăng khi nhóm thật sự đi (la bàn biến mất, morale đổi hoặc vào trận).
        `before`: morale vừa đọc ở ngã rẽ (at_junction), không đọc lại. Số lần bấm giữ qua các lần vào lại đây, tới khi
        nhóm đi được."""
        v, route = self.vision, self.route
        d = step.go
        self.log(t('log_route_step', n=route.index + 1, total=route.total, dir=d))

        def same(im):
            return v.screen(im) == 'explore' and set(v.compass(im)) == set(options)

        while True:
            if self.way_taps < TAPS:
                self.pause(SETTLE_DEFAULT)
                if not self.click(options[d], same, d, strict=False, spread=COMPASS_SPREAD):
                    if self.skipped_tap(d, 'direction buttons changed'):
                        self.junction_unsettled(self.grab())
                    return
                self.skip_since = None
                self.way_taps, self.way_tapped_at = self.way_taps + 1, self._game_time()
            self.pending_move, self.way_unsure, self.way_before = True, False, before
            moved = self.moved(options, before)
            if moved is None:
                return
            if moved:
                self.advance_route()
                return
            self.trace(f'{d}: no change after {ANSWER_WAIT} s')
            if self.way_taps >= TAPS:
                raise BotError(t('err_stuck', what=d, n=TAPS) + t('image', path=self.save_debug(self.grab(), 'stuck')))

    def advance_route(self):
        self.route.advance()
        self.pending_move = self.way_unsure = False
        self.skip_since = None
        self.way_taps = 0
        self.steps += 1
        self.on_update(self)

    def moved(self, options, before):
        """True: nhóm đã đi (la bàn biến mất liên tục MOVE_HOLD giây, hoặc morale đổi); 'battle': vào trận; False: la bàn vẫn hiện
        ANSWER_WAIT giây; None: màn khác chen vào, hoặc màn bị che quá COVERED_LIMIT giây. Quá UNKNOWN_LIMIT giây sau cú
        bấm mà la bàn cứ hiện rồi mất: dừng."""
        v = self.vision
        walking_since = None
        standing, covered = Shown(), Shown()
        while True:
            img = self.grab()
            s = self.known_screen(img)
            now = self._game_time()
            if s == 'battle':
                return 'battle'
            if s not in (None, 'explore'):
                return None
            compass = {}
            if s == 'explore':
                morale = v.morale(img)
                if before is not None and morale is not None and morale != before:
                    return True
                compass = v.compass(img)
                walking_since = None if compass else walking_since or now
                if walking_since and now - walking_since >= MOVE_HOLD:
                    return True
            if standing.look(now, bool(compass)) >= ANSWER_WAIT:
                return False
            if covered.look(now, s is None) >= COVERED_LIMIT:
                return self.covered_too_long(img)
            if now - self.way_tapped_at >= UNKNOWN_LIMIT:
                self.junction_unsettled(img)
            time.sleep(0.05)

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
            return now is not None and abs(now[0] - x) <= 8 and abs(now[1] - y) <= LABEL_BOB

        if self.portal_taps >= TAPS and self.portal_stood:
            raise BotError(t('err_stuck', what='Clear Portal', n=TAPS)
                           + t('image', path=self.save_debug(img, 'stuck')))
        if self.portal_taps < TAPS:
            if self.read_morale() is None:
                self.trace('Clear Portal: Morale not read, keeping the last value')
            self.pause(SETTLE_DEFAULT)
            if not self.click((x, min(BASE_H - 30, y + LABEL_TAP_DY)), same_portal, 'Clear Portal', strict=False,
                              spread=(10, 10)):
                if self.skipped_tap('Clear Portal', why[0] if why else 'check failed'):
                    self.portal_unsettled(self.grab())
                return
            self.skip_since = None
            self.portal_taps, self.portal_tapped_at, self.portal_stood = self.portal_taps + 1, self._game_time(), False
            self.log(t('log_object', what=t('obj_lbl_portal')))
        if self.wait_answer(lambda im: v.portal_label(im) is not None, self.on_other_screen('explore'),
                            self.portal_unsettled, self.portal_unanswered, self.portal_tapped_at) is None:
            self.trace('Clear Portal: no popup after the tap')

    def portal_unanswered(self, img):
        self.portal_stood = True

    def portal_unsettled(self, img):
        raise BotError(t('err_target_moving', what=t('obj_lbl_portal'), secs=f'{UNKNOWN_LIMIT:.0f}')
                       + t('image', path=self.save_debug(img, 'stuck')))

    def handle_defeat(self, img):
        v = self.vision
        if self.retried and self.wait_for(lambda im: v.screen(im) != 'defeat', FADE_WAIT) is not None:
            return
        self.defeat_since = self.defeat_since or self._game_time()
        if v.retry_free(img) and not self.retried:
            self.retry()
        else:
            self.leave()
        if self.defeat_since and self._game_time() - self.defeat_since > STATIC_LIMIT:
            raise BotError(t('err_static', secs=f'{STATIC_LIMIT:.0f}')
                           + t('image', path=self.save_debug(img, 'stuck_defeat')))

    def retry(self):
        v = self.vision
        is_defeat = self.on_screen('defeat')

        def tapped():
            self.retry_tapped, self.defeat_since = True, None

        self.act(RETRY, is_defeat, 'Retry', spread=RETRY_SPREAD, settle=SETTLE['mvp'],
                 check=lambda im: is_defeat(im) and v.retry_free(im), on_tap=tapped)

    def leave(self):
        v = self.vision

        def can_leave(live):
            return (v.screen(live) == 'defeat' and v.leave_ok(live)
                    and (self.retried or not v.retry_free(live)))

        def tapped():
            self.defeat_since = None
            if not self.leaving:
                self.leaving = True
                self.log(t('log_leave_paid' if self.retried else 'log_leave_no_free_retry'), 'warn')

        self.act(LEAVE, can_leave, 'Leave', spread=LEAVE_SPREAD, settle=SETTLE['mvp'], on_tap=tapped)

    def handle_retry_popup(self, img):
        """Popup xác nhận Retry: Confirm chỉ khi tool vừa bấm Retry (có "Free") và nút Confirm ghi "Free"; không thì
        Cancel và dừng (không bao giờ tốn Skystone)."""
        v = self.vision
        still = self.on_screen('retry_popup')
        if not (self.retry_tapped and not self.retried and v.retry_pop_free(img)):
            self.watching = False
            self.act(RETRY_POP_CANCEL, still, 'Cancel', spread=RETRY_POP_CANCEL_SPREAD)
            raise BotError(t('err_retry_not_free') + t('image', path=self.save_debug(img, 'retry_not_free')))

        if self.confirm_taps and self._game_time() - self.confirm_tapped_at < ANSWER_WAIT:
            return
        if self.confirm_taps >= TAPS:
            raise BotError(t('err_stuck', what='Confirm (Free)', n=TAPS)
                           + t('image', path=self.save_debug(img, 'stuck')))
        self.pause(SETTLE_DEFAULT)
        if not self.click(RETRY_POP_CONFIRM, lambda im: still(im) and v.retry_pop_free(im), 'Confirm (Free)',
                          strict=False, spread=RETRY_POP_CONFIRM_SPREAD):
            return
        self.confirm_taps, self.confirm_tapped_at = self.confirm_taps + 1, self._game_time()
        self.question_gone_since = None
        after = self.wait_for(lambda im: not still(im), ANSWER_WAIT)
        if after is None or self.known_screen(after) is None:
            return
        self.free_retry_used()
        start = time.time()
        gone = self.wait_for(lambda im: v.screen(im) != 'defeat', FADE_WAIT) is not None
        self.trace(f'defeat fade after Confirm (Free): {time.time() - start:.2f} s' + ('' if gone else ', still up'))

    def free_retry_used(self):
        self.retried = self.exiting = True
        self.log(t('log_retry'), 'warn')

    def late_confirm(self, s):
        if not self.confirm_taps or self.retried:
            return
        if s == 'retry_popup':
            self.question_gone_since = None
        elif s is not None:
            self.free_retry_used()
        else:
            self.question_gone_since = self.question_gone_since or self._game_time()
            if self._game_time() - self.question_gone_since >= GONE_HOLD:
                self.free_retry_used()

    def head_for_exit(self, img):
        """Đã Retry: phòng có Clear Portal thì bấm cổng; không thì tắt Auto (nhóm không tự đi vào trận cũ) rồi mở bản đồ."""
        v = self.vision
        if v.portal_label(img) is not None:
            self.tap_portal(img)
            return
        self.pin_tapped = False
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
        self.map_looks += 1
        if pin is None or self.map_looks > TAPS:
            raise BotError(t('err_no_exit') + t('image', path=self.save_debug(img, 'no_exit')))

        def same_pin(live):
            now = v.start_pin(live) if is_map(live) else None
            return now is not None and abs(now[0] - pin[0]) <= 4 and abs(now[1] - pin[1]) <= 4

        self.pause(SETTLE_DEFAULT)
        if not self.click(pin, same_pin, t('what_start_pin'), strict=False, spread=(4, 4)):
            return
        self.pin_tapped = True
        if self.wait_answer(is_map, self.on_other_screen('map')) is None:
            self.pin_tapped = False
            self.log(t('log_pin_no_popup'), 'warn')
            self.act(MAP_CLOSE, is_map, 'Close')

    def tap_battle_auto(self, at):
        self.wait_pointer()
        pointer_moved = self._cursor_moved
        return self.battle_auto_stays_off() and self.click(
            at, lambda im: self._cursor_moved == pointer_moved and self.vision.battle_auto_off_point(im) is not None,
            'Auto', strict=False, spread=BATTLE_AUTO_SPREAD)

    def battle_auto_stays_off(self):
        started, frames = time.time(), 0
        while frames < BATTLE_AUTO_STILL_FRAMES or time.time() - started < BATTLE_AUTO_STILL:
            look_started = time.time()
            if self.vision.battle_auto_off_point(self.grab()) is None:
                return False
            frames += 1
            slow = time.time() - look_started >= BATTLE_AUTO_SLOW_LOOK
            self._stop.wait(random.uniform(*(BATTLE_AUTO_SLOW_GAP if slow else BATTLE_AUTO_STILL_GAP)))
        return True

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
        deadline = self._game_time() + ENTRY_TOPBAR_WAIT
        while self._game_time() < deadline and not self.vision.topbar_ok(self.grab()):
            self._stop.wait(0.2)
            self.check_stop()
        for _ in range(2):
            if not self.set_auto(True):
                break
        self.auto_checked = self._game_time()

    def handle_camp(self, s, img):
        v = self.vision
        self.camped = True
        if s == 'camp_scene':
            bubbles = v.camp_bubbles(img)
            if not bubbles:
                self.camp_empty_since = self.camp_empty_since or self._game_time()
                if self._game_time() - self.camp_empty_since > STATIC_LIMIT:
                    raise BotError(t('err_camp_no_talk', secs=f'{STATIC_LIMIT:.0f}')
                                   + t('image', path=self.save_debug(img, 'camp_no_talk')))
                return
            self.camp_empty_since = None
            left = [b for b in bubbles if all(abs(b[0] - x) > 25 for x in self.camp_skipped)]
            if not left:
                if self.stands_too_long():
                    self.stop_on_screen(s, img)
                self.log(t('log_camp_leave'), 'warn')
                self.act(CAMP_BACK, self.on_screen('camp_scene'), 'Back', spread=(6, 4))
                return
            x, y = left[0]
            self.camp_hero_x = x
            self.pause(SETTLE_DEFAULT)
            self.click((x, y + CAMP_BUBBLE_DY), self.on_screen('camp_scene'), t('what_hero'), strict=False,
                       spread=(6, 6))
            self.wait_answer(self.on_screen('camp_scene'), self.on_other_screen('camp_scene'))
        elif s == 'camp_topic':
            self.pause(0.4)
            img = self.grab()
            at = v.camp_topic(img)
            if at is None:
                self.log(t('log_no_good_topic'), 'warn')
                if self.camp_hero_x is not None:
                    self.camp_skipped.append(self.camp_hero_x)
                self.act(CAMP_TOPIC_BACK, self.on_screen('camp_topic'), 'Back', spread=(6, 4))
                return
            self.act(at, self.on_screen('camp_topic'), t('what_topic'), spread=(20, 6))
        else:
            self.pause(0.4)
            self.click(DIALOG_TAP, self.on_screen('camp_dialog'), t('what_dialog'), strict=False, spread=(30, 10))
            self._stop.wait(0.5)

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

    def _entry_offer(self, img, screen):
        return (self.vision.labyrinth_title_key(img, screen), self.vision.area_key(img, screen),
                self.vision.team_power_key(img) if screen == 'team' else None)

    def _verified_offer(self, img, screen):
        deadline = self._game_time() + TITLE_REREAD
        while True:
            try:
                self._require_labyrinth(img, screen)
                offer = self._entry_offer(img, screen)
                if offer[0] is None or offer[1] is None:
                    raise BotError(t('err_labyrinth_unverified', expected=t('route_scope')))
                return offer
            except LabyrinthMismatch:
                raise
            except BotError:
                if self._game_time() > deadline:
                    raise
            self._stop.wait(0.3)
            self.check_stop()
            img = self.grab()
            if self.vision.screen(img) != screen:
                if self._team_opened(img):
                    return None
                raise BotError(t('err_entry_screen_changed'))

    def _team_opened(self, img):
        return self.team_selected and self.vision.screen(img) == 'team'

    def _same_names(self, live, screen, offer):
        return (same_key(self.vision.labyrinth_title_key(live, screen), offer[0])
                and same_key(self.vision.area_key(live, screen), offer[1]))

    def _may_enter(self, live, screen, offer):
        if self.vision.screen(live) != screen:
            raise BotError(t('err_entry_screen_changed'))
        if not self._same_names(live, screen, offer):
            raise BotError(t('err_labyrinth_unverified', expected=t('route_scope')))
        self.check_stop()
        return True

    def _select_team(self, img):
        offer = self._verified_offer(img, 'area_select')
        if offer is None:
            return
        still = self.on_screen('area_select')
        sent = []

        def tapped():
            sent.append(True)
            self.team_selected = True

        def check(live):
            if self._team_opened(live):
                return False
            if sent:
                return still(live) and self._same_names(live, 'area_select', offer)
            return self._may_enter(live, 'area_select', offer)

        self.act(SELECT_TEAM, still, 'Select Team', check=check, on_tap=tapped)

    def _press_start(self, img):
        offer = self._verified_offer(img, 'team')
        self.pause(SETTLE_DEFAULT)
        tapped = []

        def check(live):
            tapped[:] = [self._entry_offer(live, 'team')]
            return self._may_enter(live, 'team', offer)

        self.click(TEAM_START, check, 'Start')
        self.entered, self.entry_check = True, True
        self.loading = StartPressed(tapped[0], self._game_time())
        self.log(t('log_wait_entry'))

    def _start_offered(self, live):
        offer = self.loading.offer
        return (self.vision.screen(live) == 'team' and self._same_names(live, 'team', offer)
                and same_key(self.vision.team_power_key(live), offer[2], TEAM_POWER_DIFF))

    def _wait_entry(self, img, s):
        start, now = self.loading, self._game_time()
        start.screen = s
        covered = start.covered.look(now, s == 'popup')
        offered = self._start_offered(img)
        shown = start.offered.look(now, offered)
        waited = now - start.tapped_at
        if offered and waited < UNKNOWN_LIMIT:
            if shown < ANSWER_WAIT:
                return
            if start.taps < TAPS:
                self.trace(f'Start: the team setup is still open, tap {start.taps + 1} of {TAPS}')
                if self.click(TEAM_START, self._start_offered, 'Start', strict=False):
                    start.taps, start.tapped_at, start.offered = start.taps + 1, self._game_time(), Shown()
                return
        elif not offered and waited < STATIC_LIMIT and covered < COVERED_LIMIT:
            return
        raise BotError(t('err_team_entry_timeout') + t('image', path=self.save_debug(img, 'entry')))

    def _mark_activity(self):
        if not self._on_activity:
            return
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
            if self.retried:
                raise Finished(t('done_lost_twice'), 'failed')
            raise Finished(t('done_lost_no_free_retry'), 'failed')
        if self.exiting:
            raise Finished(t('done_lost_left'), 'stopped')
        if not self.route.done:
            raise Finished(t('err_route_not_finished'), 'failed')
        raise Finished(t('done_exit', battles=self.battles, morale=self.morale))

    def _loop(self):
        v = self.vision
        deadline = self._game_time() + TITLE_REREAD
        while True:
            img = self.grab()
            first = v.screen(img)
            if first in ('area_select', 'team', 'auto_assign'):
                break
            if self._game_time() > deadline:
                raise BotError(t('err_not_ready') + t('image', path=self.save_debug(img, 'not_ready')))
            self._stop.wait(0.3)
        if first != 'auto_assign':
            deadline = self._game_time() + TITLE_REREAD
            while True:
                try:
                    self._require_labyrinth(img, first)
                    break
                except LabyrinthMismatch:
                    raise
                except BotError:
                    if self._game_time() > deadline:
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
        self.pin_tapped = False
        self.entry_check = True
        self.auto_checked = 0.0
        self.left_labyrinth, self.entered = False, False
        self.watching = True
        while True:
            self.start_afresh()
            try:
                self._play()
            except ConnectionLost:
                self._stop.wait(LOOP_SLEEP)

    def _play(self):
        v = self.vision
        clock = self._game_time
        away = self.paused_secs
        window_shown = Shown()
        ref, still_since, known_at = None, clock(), clock()
        explore_since = None
        tutorial_at, tutorial_shown, tutorial_taps = None, Shown(), 0
        last_screen = 'start'
        while True:
            img = self.grab()
            if self.paused_secs != away:
                away, ref = self.paused_secs, None
                self.unsettled_since, self.camp_empty_since = None, None
            s = v.screen(img)
            if s != last_screen:
                self.trace(f'screen {s}')
                last_screen = s
            message = s == 'connection'
            s = None if message else s
            strange = self.covered_by_window(img)
            known = s is not None and not strange
            window_secs = window_shown.look(clock(), strange)
            if known and s != self.stand.screen:
                self.stand = Stand(s, clock())
            self.stand.look(clock(), known)
            if known:
                known_at = clock()
                if s != 'explore':
                    explore_since, self.unsettled_since, self.skip_since = None, None, None
                if s != 'camp_scene':
                    self.camp_empty_since = None
                if s != 'defeat':
                    self.defeat_since = None
            if s in ('team', 'explore', 'battle'):
                self.assign_since = None
            if tutorial_at is not None and s not in (None, 'tutorial', 'story_skip', 'popup'):
                tutorial_at, tutorial_taps = None, 0
            tutorial_secs = tutorial_shown.look(clock(), s == 'tutorial')
            moved = False
            if s is not None or message and ref is None:
                ref, still_since = None, clock()
            elif not message:
                small = self._small(img)
                moved = ref is not None and (small.shape != ref.shape or np.abs(small - ref).mean() > STILL_DIFF)
                if ref is None or moved:
                    ref, still_since = small, clock()
            if self.in_battle and moved and self.loss:
                self.watch_loss(True)
            if self.disconnected and (s is not None or not self.loss):
                self.disconnected = False
                self.log(t('log_reconnected'))
            self.late_confirm(s if known else None)
            if self.loading:
                if s == 'auto_assign':
                    self.loading, self.entered = None, False
                elif s in TEAM_ENTRY_SCREENS and s == self.loading.screen:
                    self.loading = None
                    self.trace(f'confirmed entry on {s}')
                    self.log(t('log_entered'))
                    self._mark_activity()
                elif self.disconnected:
                    self.loading.start_over(clock())
                else:
                    self._wait_entry(img, s)
                    time.sleep(LOOP_SLEEP)
                    continue
            if self.in_battle and s not in ('battle', None, 'skip', 'story_skip', 'retry_popup'):
                self.in_battle = False
                if s == 'defeat':
                    self.losses += 1
                    self.log(t('log_battle_lost', n=self.battles + 1,
                               secs=f'{clock() - self.battle_started:.0f}'), 'warn')
                else:
                    self.battles += 1
                    self.log(t('log_battle_won', n=self.battles, secs=f'{clock() - self.battle_started:.0f}'), 'win')
                    self.auto_checked = 0.0
                self.on_update(self)
                if s == 'explore':
                    morale = self.read_morale()
                    if morale is not None:
                        self.log(t('log_morale', morale=morale))
            if self.in_battle and clock() - self.battle_started > self.cfg.battle_timeout_min * 60:
                raise BotError(t('err_battle_timeout', mins=f'{self.cfg.battle_timeout_min:g}')
                               + t('image', path=self.save_debug(img, 'battle_timeout')))
            if (known and not self.in_battle and self.stands_too_long()
                    and (s in ANSWERING_SCREENS or s == 'explore' and self.exiting)):
                self.stop_on_screen(s, img)
            if s == 'skip':
                self.log(t('log_skip_button'))
                self.act(v.skip_point(img), self.on_screen('skip'), 'Skip', spread=STORY_SPREAD)
            elif s == 'story_skip':
                self.act(SKIP_CONFIRM, self.on_screen('story_skip'), 'Confirm')
            elif s == 'tutorial':
                if tutorial_at is None or tutorial_secs >= ANSWER_WAIT:
                    if tutorial_taps >= TAPS:
                        raise BotError(t('err_stuck', what='Skip Tutorial', n=TAPS)
                                       + t('image', path=self.save_debug(img, 'stuck')))
                    if tutorial_at is None:
                        self.log(t('log_skip_tutorial'))
                    self.pause(SETTLE_DEFAULT)
                    if self.click(v.skip_tutorial_point(img), self.on_screen('tutorial'), 'Skip Tutorial',
                                  strict=False, spread=STORY_SPREAD):
                        tutorial_at, tutorial_shown, tutorial_taps = clock(), Shown(), tutorial_taps + 1
            elif strange:
                if window_secs >= COVERED_LIMIT:
                    self.unknown_popup(img)
            elif s == 'popup':
                self.handle_popup(img)
            elif s == 'auto_assign':
                if self.assign_since is None:
                    self.assign_since = clock()
                    self.log(t('log_set_team'), 'warn')
                elif clock() - self.assign_since > AUTO_ASSIGN_WAIT:
                    raise BotError(t('err_assign_timeout', secs=f'{AUTO_ASSIGN_WAIT:.0f}')
                                   + t('image', path=self.save_debug(img, 'auto_assign')))
            elif self.assign_since is not None and s is None:
                if clock() - self.assign_since > AUTO_ASSIGN_WAIT:
                    raise BotError(t('err_assign_timeout', secs=f'{AUTO_ASSIGN_WAIT:.0f}')
                                   + t('image', path=self.save_debug(img, 'auto_assign')))
            elif s == 'tap_close':
                self.close_popups(img)
            elif s == 'defeat':
                self.handle_defeat(img)
            elif s == 'retry_popup':
                self.handle_retry_popup(img)
            elif s == 'battle':
                if not self.in_battle:
                    self.in_battle, self.battle_started = True, clock()
                    self.battle_auto_at, self.battle_auto_streak, self.battle_auto_taps = 0.0, 0, 0
                    self.log(t('log_battle', n=self.battles + 1))
                    if self.pending_move and not self.way_unsure and not self.route.done:
                        self.trace(f'route step {self.route.index + 1}: move confirmed by a battle')
                        self.advance_route()
                auto_wait = BATTLE_AUTO_AGAIN if self.battle_auto_streak else BATTLE_AUTO_EVERY
                if self.battle_auto_taps < BATTLE_AUTO_TAPS and clock() - self.battle_auto_at >= auto_wait:
                    self.battle_auto_at = clock()
                    at = v.battle_auto_off_point(img)
                    self.battle_auto_streak = self.battle_auto_streak + 1 if at else 0
                    if at and self.battle_auto_streak >= 2:
                        if self.tap_battle_auto(at):
                            self.battle_auto_taps += 1
                            self.log(t('log_auto_on'))
                        self.battle_auto_streak = 0
            elif s == 'explore' and self.exiting:
                self.entered = True
                self._mark_activity()
                self.head_for_exit(img)
            elif s == 'explore' and self.entry_check:
                self.entry_check = False
                self.entered = True
                self._mark_activity()
                self.entry_auto_on()
            elif s == 'explore':
                self.entered = True
                self._mark_activity()
                if clock() - self.auto_checked >= AUTO_CHECK_EVERY:
                    self.auto_checked = clock()
                    self.set_auto(True)
                    continue
                if (self.pending_move and self.route.index == self.route.total - 1
                        and v.portal_label(img) is not None):
                    self.trace('route: last move confirmed by the Clear Portal label')
                    self.advance_route()
                options = v.compass(img)
                if options:
                    explore_since = None
                    if self.pause_point():
                        continue
                    self.at_junction(img, options)
                elif self.route.done and v.portal_label(img) is not None:
                    self.tap_portal(img)
                else:
                    explore_since = explore_since or clock()
                    if clock() - explore_since > UNKNOWN_LIMIT:
                        raise BotError(t('err_static', secs=f'{UNKNOWN_LIMIT:.0f}')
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
                self._select_team(img)
            elif s == 'team':
                if self.left_labyrinth:
                    self._finish()
                if self.entered:
                    raise BotError(t('err_team_again') + t('image', path=self.save_debug(img, 'team_again')))
                self._press_start(img)
            elif self.disconnected:
                waited, limit = (still_since, STATIC_LIMIT) if self.in_battle else (self.loss.since, CONNECTION_WAIT)
                if clock() - waited > limit:
                    self.no_connection(img)
            else:
                if tutorial_at is not None and clock() - tutorial_at > STATIC_LIMIT:
                    self.unknown_popup(img)
                if clock() - still_since > STATIC_LIMIT:
                    raise BotError(t('err_static', secs=f'{STATIC_LIMIT:.0f}')
                                   + t('image', path=self.save_debug(img, 'unknown_screen')))
                if not self.in_battle and clock() - known_at > UNKNOWN_LIMIT:
                    raise BotError(t('err_unknown_screen', secs=f'{UNKNOWN_LIMIT:.0f}')
                                   + t('image', path=self.save_debug(img, 'unknown_screen')))
            if known:
                known_at = clock()
            self._stop.wait(BATTLE_SLEEP if s == 'battle' else LOOP_SLEEP)

    def _run(self):
        keep_awake(True)
        self.started = datetime.now()
        failed = False
        try:
            prepare_emulator(self.win, self.cfg.auto_restore, self.log, t, restore_emulator, 'log_auto_restored')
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
            self._on_crash(e)
            failed = True
        finally:
            try:
                self.win.release()
            except (OSError, pywintypes.error, BotError):
                pass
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
