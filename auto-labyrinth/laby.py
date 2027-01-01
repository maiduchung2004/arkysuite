"""Rules of the run (specs/pc/AUTO_LABYRINTH.md):
- Only Tirel Castle in Chaos, Area 1, along routes.py, or all of it (explore_bot.py). The maze and Area names are read
  first; a wrong name stops the run before any tap. Auto Assign popup: tap nothing, the player assigns the team.
- Auto walks the corridors; the tool taps only at junctions, after matching the direction buttons with the next route
  step. An unknown set of buttons stops the run.
- Retry only when it says "Free", at most once, and Confirm only while the popup still says "Free". A Retry with a
  Skystone price is never tapped: Leave instead.
- After a loss: tap only the starting waypoint, located from the Area 2 label, and only when it is white. Label not
  seen, pin grey, or pin covered by a direction button: stop.
- Tap only when the frame captured right before shows the expected screen. Unknown screen or popup: wait, then stop.
Coordinates are on the 960x540 base frame; wider emulator frames shift them by anchor group (shared/base_layout.py).
Waits and tap counts: specs/WAITS.md.
"""
from __future__ import annotations

import base64
import csv
import ctypes
import json
import os
from pathlib import PureWindowsPath
import random
import re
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

ROOT = os.path.dirname(os.path.abspath(__file__))
SHARED = os.path.join(os.path.dirname(ROOT), 'shared')
if SHARED not in sys.path:
    sys.path.append(SHARED)

from adb_game import TouchNotSent, restore_emulator                                    # noqa: E402
import history_ui                                                        # noqa: E402
from base_frame import BASE_H, BASE_W                                     # noqa: E402
from base_layout import BaseEmuWindow, layout, shift_pt, shift_reg        # noqa: E402
from bot_base import (IDLE_FROZEN_CHECK, WAKE_COOLDOWN, DiagBuffer, WhiteIcon, is_picture_frozen,  # noqa: E402
                      prepare_emulator, wake_frozen_window)
from run_log import RunLog                                                # noqa: E402
from run_waits import (ANSWER_WAIT, CONNECTION_TAP_EVERY, CONNECTION_WAIT, SAME_LOSS, STILL_WAIT, TAPS,  # noqa: E402
                       UNKNOWN_WAIT, RunWaits)
from steam_window import (CONNECTION_TAP, capture_blocked, connection_error, is_elevated,  # noqa: E402
                          process_elevated, wake_window_no_focus)
import tap_random                                                         # noqa: E402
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
MODES = ('route', 'explore')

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
EXPLORE_RATE_REGION = ((12, 488, 168, 528), 'L')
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
AUTO_GAP = (0.1, 0.6)
AUTO_GAPS = 6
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
CAMP_BACK_REGION = ((0, 0, 130, 60), 'L')
CAMP_BACK = ((55, 25), 'L')
CAMP_TOPIC_BACK = ((55, 25), 'L')
CAMP_LEFT_REGION = ((380, 475, 580, 520), 'C')
CAMP_BUBBLE_REGION = ((150, 150, 820, 440), 'C')
CAMP_BUBBLE_DY = 45
CAMP_TOPIC_REGION = ((610, 100, 810, 150), 'C')
CAMP_TOPICS = (((710, 192), 'C'), ((710, 298), 'C'))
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

SCREEN_THRESHOLD = 0.75
COVERED_BRIGHT = 0.7
ELSEWHERE_WAIT = 15.0
TITLE_REREAD = 3.0
ANSWERING_SCREENS = ('skip', 'story_skip', 'tutorial', 'popup', 'tap_close', 'defeat', 'retry_popup', 'map', 'camp_topic',
                     'clear', 'mvp', 'area_select')
TEAM_ENTRY_SCREENS = ('explore', 'battle', 'story_skip', 'skip', 'tutorial', 'tap_close')
SETTLE = {'mvp': 1.5}
SETTLE_DEFAULT = 0.3
SETTLE_POPUP = 0.6
NPC_WAKE_WAIT = 0.6  # the NPC ignores the first tap, however long it was in sight (9 of 9 at 0.4-21 s): tap again soon
NPC_BOB = 16         # px: the "…" bubble moves up and down by 13
GONE_HOLD = 0.75
FADE_WAIT = 1.5
CLEAR_FIRST = 2.1
LOOP_SLEEP = 0.1
BATTLE_SLEEP = 0.8
LONGEST_REST = 1.0
STILL_DIFF = 2.0
JUNCTION_STABLE = 0.6
JUNCTION_STABLE_SINGLE = 1.8
JUNCTION_WAIT = 4.0
MOVE_HOLD = 0.4
CLICK_MOVE_DELAY = 0.05
CLICK_HOLD = 0.10
DRAG_STEPS, DRAG_STEP_SECS = 12, 0.02
DRAG_HOLD = 0.2         # the pointer rests before it lets go, so the map does not glide on
DRAG_MS = 800           # the emulator swipe cannot rest at its end, so it is slow
MIN_SHARP_W = 960
TAP_DELAY = (tap_random.TOOL_DELAY[0], tap_random.TOOL_DELAY[1])
TAP_HOLD = (tap_random.TOOL_HOLD[0], tap_random.TOOL_HOLD[1])
TAP_OFFSET = tap_random.TAP_OFFSET
HISTORY = os.path.join(LOGS, 'history.csv')
RECENT_FRAMES, RECENT_EVERY = 30, 0.5
DIAG = os.path.join(LOGS, 'diag')
DIAG_KEEP_RUNS = 5
STOPPED_FRAMES = 3
HISTORY_FIELDS = ['started', 'minutes', 'battles', 'morale', 'outcome', 'result']

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass


def imread(path, flags=cv2.IMREAD_COLOR):
    """cv2.imread cannot open paths with Vietnamese letters, so read through numpy."""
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
    reg, anchor = spec
    return shift_reg(reg, layout(img)[ANCHORS[anchor]], img.shape[1])


def point(img, spec):
    pt, anchor = spec
    return shift_pt(pt, layout(img)[ANCHORS[anchor]])


def inside(pt, box):
    x, y = pt
    x0, y0, x1, y1 = box
    return x0 <= x <= x1 and y0 <= y <= y1


class BotError(Exception):
    """`code`: the i18n key of the text, for the log (the text is translated)."""

    def __init__(self, text, code=''):
        super().__init__(text)
        self.code = code


class LabyrinthMismatch(BotError):
    """Another Labyrinth's name was read (not just covered text): stop at once, do not read again."""


class StopRequested(Exception):
    pass


class ConnectionLost(Exception):
    pass


class Finished(Exception):
    """Run ended on the area select screen; outcome: 'done' (route finished), 'stopped' (lost, then left) or
    'failed'."""

    def __init__(self, key, outcome='done', **kw):
        super().__init__(t(key, **kw))
        self.code, self.outcome = key, outcome


def stop_error(key, kind=BotError, **kw):
    return kind(t(key, **kw), key)


def shown_name(what):
    """Taps are named in English for the log; a name that is an i18n key ('what_...') has a translated text."""
    return t(what) if what.startswith('what_') else what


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
    CAN_FREEZE_CAPTURE = True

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

    def needs_admin(self):
        """Game run as admin while the tool is not: Windows blocks clicks and resize (UIPI)."""
        if not self.hwnd:
            return False
        try:
            _, pid = win32process.GetWindowThreadProcessId(self.hwnd)
        except pywintypes.error:
            return False
        return process_elevated(pid) is True and not is_elevated()

    def client_size(self):
        if not self.hwnd:
            return 0, 0
        try:
            _, _, cw, ch = win32gui.GetClientRect(self.hwnd)
        except pywintypes.error:
            return 0, 0
        return cw, ch

    def set_client_size(self, w, h, shrink=False):
        """Returns None on success, else the i18n key of the error text."""
        try:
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
        except pywintypes.error as e:
            return 'err_need_admin' if e.winerror == 5 else 'size_fail_other'

    def cursor_on_game(self):
        try:
            pos = win32gui.GetCursorPos()
            under = win32gui.WindowFromPoint(pos)
        except pywintypes.error:
            return None
        return pos if under and ctypes.windll.user32.GetAncestor(under, 2) == self.hwnd else None

    def _post(self, msg, wparam, lparam):
        if not self.alive():
            raise stop_error('err_no_window')
        try:
            win32gui.PostMessage(self.hwnd, msg, wparam, lparam)
        except pywintypes.error as e:
            if e.winerror == 5:
                raise stop_error('err_need_admin') from None
            raise

    def _content_rect(self):
        if not self.hwnd:
            return None
        try:
            _, _, cw, ch = win32gui.GetClientRect(self.hwnd)
        except pywintypes.error:
            return None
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
        if not self.alive() or self.minimized():
            return None
        rect = self._content_rect()
        if rect is None:
            return None
        ox, oy, w, h, cw, ch = rect
        import win32ui
        hwnd_dc = win32gui.GetWindowDC(self.hwnd)
        mfc_dc = win32ui.CreateDCFromHandle(hwnd_dc)
        mem_dc = mfc_dc.CreateCompatibleDC()
        bmp = win32ui.CreateBitmap()
        try:
            bmp.CreateCompatibleBitmap(mfc_dc, cw, ch)
            mem_dc.SelectObject(bmp)
            ctypes.windll.gdi32.PatBlt(mem_dc.GetSafeHdc(), 0, 0, cw, ch, 0x00000042)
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

    def capture_blocked(self):
        return capture_blocked(self.hwnd) if self.alive() else None

    def reset_capture(self):
        pass

    def wake_no_focus(self):
        return wake_window_no_focus(self.hwnd) if self.alive() else False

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

    def click(self, bx, by, hold=CLICK_HOLD, before_down=None):
        """`before_down()` runs after the pointer move, right before the button goes down; if it raises, nothing was
        pressed."""
        rect = self._content_rect()
        if rect is None:
            raise stop_error('err_no_rect')
        ox, oy, w, h, _, _ = rect
        lp = win32api.MAKELONG(int(ox + bx * w / BASE_W), int(oy + by * h / BASE_H))
        self._post(win32con.WM_MOUSEMOVE, 0, lp)
        time.sleep(CLICK_MOVE_DELAY)
        self._post(win32con.WM_MOUSEMOVE, 0, lp)
        if before_down:
            before_down()
        self._held = lp
        self._post(win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, lp)
        try:
            time.sleep(hold)
            self._post(win32con.WM_MOUSEMOVE, win32con.MK_LBUTTON, lp)
        finally:
            self.release()

    def drag(self, x0, y0, x1, y1, before_down=None):
        """Moves the big map. `before_down()` as in click()."""
        rect = self._content_rect()
        if rect is None:
            raise stop_error('err_no_rect')
        ox, oy, w, h, _, _ = rect

        def at(x, y):
            return win32api.MAKELONG(int(ox + x * w / BASE_W), int(oy + y * h / BASE_H))
        self._post(win32con.WM_MOUSEMOVE, 0, at(x0, y0))
        time.sleep(CLICK_MOVE_DELAY)
        if before_down:
            before_down()
        self._held = at(x0, y0)
        self._post(win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, self._held)
        try:
            time.sleep(CLICK_MOVE_DELAY)
            for k in range(1, DRAG_STEPS + 1):
                self._held = at(x0 + (x1 - x0) * k / DRAG_STEPS, y0 + (y1 - y0) * k / DRAG_STEPS)
                self._post(win32con.WM_MOUSEMOVE, win32con.MK_LBUTTON, self._held)
                time.sleep(DRAG_STEP_SECS)
            time.sleep(DRAG_HOLD)
        finally:
            self.release()


class EmuWindow(BaseEmuWindow):
    """Hold and double tap do not exist on the ADB path and raise at once (safe stop)."""

    def release(self):
        """No-op: ADB only taps, so there is no hold to release."""

    def press(self, *_args, **_kw):
        raise stop_error('err_emu_unsupported')

    def drag(self, x0, y0, x1, y1, before_down=None):
        """Moves the big map. Sent once: after an error the swipe may have reached the game, the next picture tells."""
        (x0, y0), (x1, y1) = self._to_device(x0, y0), self._to_device(x1, y1)
        self._start_touch()
        if before_down:
            before_down()
        if self.touch is not None:
            try:
                self.touch.swipe(x0, y0, x1, y1, DRAG_MS)
                return
            except TouchNotSent as e:
                self._drop_touch(reason=f'TouchNotSent: {e}')
            except Exception as e:
                self._drop_touch(reason=f'{type(e).__name__}: {e}')
                return
        self._input(f'swipe {x0} {y0} {x1} {y1} {DRAG_MS}', before_send=before_down)

    def double_click(self, *_args, **_kw):
        raise stop_error('err_emu_unsupported')


class MoraleReader:
    """assets/digits.png holds one GW x GH cell per digit; a minus sign is a short horizontal dash right before the
    first digit."""
    GW, GH = 8, 14

    def __init__(self, sheet=None):
        if sheet is None:
            sheet = imread(os.path.join(ASSETS, 'digits.png'), cv2.IMREAD_GRAYSCALE)
        if sheet is None:
            raise FileNotFoundError(t('err_assets_missing', name='digits'))
        self.t = {str(d): sheet[:, d * self.GW:(d + 1) * self.GW].astype(np.float32) / 255 for d in range(10)}

    @classmethod
    def glyphs(cls, crop):
        """Returns [(x, '-' or 'd', GW x GH digit image)] from left to right."""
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
_ocr_problem = None


def _read_labyrinth_title(crop):
    """None: not read, and `_ocr_problem` says why. Empty text: the reader ran and saw no letters."""
    global _ocr_problem
    _ocr_problem = None
    if os.name != 'nt':
        _ocr_problem = 'not Windows'
        return None
    try:
        scaled = cv2.resize(crop, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
        scaled = cv2.copyMakeBorder(scaled, 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=(0, 0, 0))
        ok, png = cv2.imencode('.png', scaled)
        if not ok:
            _ocr_problem = 'no PNG'
            return None
        exe = os.path.join(win32api.GetSystemDirectory(), 'WindowsPowerShell', 'v1.0', 'powershell.exe')
        result = subprocess.run(
            [exe, '-NoLogo', '-NoProfile', '-NonInteractive', '-EncodedCommand', _LABYRINTH_OCR_COMMAND],
            input=base64.b64encode(png), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=_LABYRINTH_OCR_TIMEOUT, creationflags=subprocess.CREATE_NO_WINDOW, check=True,
        )
        if len(result.stdout) <= 256:
            return result.stdout.decode('utf-8')
        _ocr_problem = f'{len(result.stdout)} bytes of text'
    except (OSError, UnicodeDecodeError, subprocess.SubprocessError, pywintypes.error, cv2.error) as e:
        _ocr_problem = ' '.join([type(e).__name__, *([f'exit={e.returncode}'] if hasattr(e, 'returncode') else [])])
    return None


def _crop(img, spec):
    if img is None or img.ndim != 3 or img.shape[0] != BASE_H or img.dtype != np.uint8:
        return None
    x0, y0, x1, y1 = region(img, spec)
    return img[y0:y1, x0:x1]


def _crop_key(crop):
    """Compared by mean difference of a small gray image, so a few pixels of ADB noise do not matter."""
    return None if crop is None else cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY).astype(np.int16)


def key_diff(a, b):
    return None if a is None or b is None or a.shape != b.shape else float(np.abs(a - b).mean())


def same_key(a, b, diff=TITLE_KEY_DIFF):
    apart = key_diff(a, b)
    return apart is not None and apart < diff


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
        self.scores = {}
        self.names_read = {}
        self.topic_arrows = []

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
        """Returns (match score, brightness relative to the template, centre of the match)."""
        tmpl = self.t[name]
        score, (x, y) = self.best(img, tmpl, region(img, spec))
        th, tw = tmpl.shape[:2]
        bright = img[y:y + th, x:x + tw].mean() / max(1.0, tmpl.mean())
        self.scores[name] = score, bright
        return score, bright, (x + tw // 2, y + th // 2)

    def _bright_match(self, img, name, spec):
        score, bright, _ = self._mark(img, name, spec)
        return score >= SCREEN_THRESHOLD and bright > COVERED_BRIGHT

    def _match(self, img, name, spec):
        return self._mark(img, name, spec)[0] >= SCREEN_THRESHOLD

    @staticmethod
    def is_connection_error(img):
        return connection_error(img)

    def popup(self, img):
        """Returns 'camping', 'waypoint', 'portal', 'other' (has a Cancel button, unknown title) or None."""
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
            text = _read_labyrinth_title(crop)
            self.names_read = {'title': (text, _ocr_problem)}
            self._title_cache = screen, key, _LABYRINTH_TITLES.get(_title_text_key(text))
        return self._title_cache[2]

    def area_ok(self, img, screen):
        spec = AREA_NAME_REGIONS.get(screen)
        crop = None if spec is None else _crop(img, spec)
        if crop is None:
            return False
        key = _crop_key(crop)
        if self._area_cache is None or self._area_cache[0] != screen or not same_key(self._area_cache[1], key):
            text = _read_labyrinth_title(crop)
            self.names_read = {**self.names_read, 'area': (text, _ocr_problem)}
            self._area_cache = screen, key, _title_text_key(text) == _title_text_key(AREA_NAME)
        return self._area_cache[2]

    def forget_names(self):
        """Read both names anew: the maze was left."""
        self._title_cache = self._area_cache = None

    def explore_rate(self, img):
        """Explore Rate on the big map in percent, None when it was not read."""
        crop = _crop(img, EXPLORE_RATE_REGION)
        # Windows OCR often takes the percent sign for "96": no rate has a 96 after its digits.
        found = re.search(r'rate\W*(\d{1,3}?)\s*(?:%|96\b)', (crop is not None and _read_labyrinth_title(crop) or '').casefold())
        return int(found[1]) if found and int(found[1]) <= 100 else None

    def npc_name(self, img):
        """OCR result is for the log only."""
        crop = _crop(img, NPC_NAME_REGION)
        return None if crop is None else _title_text_key(_read_labyrinth_title(crop))

    def screen(self, img):
        """'explore' means inside the labyrinth with nothing covering it; None means a transition or unknown screen."""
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
        """Returns {'N': (x, y), ...} for the lit direction buttons not covered by a popup."""
        out = {}
        reach = COMPASS_HALF + COMPASS_PAD
        for d, (cx, cy) in COMPASS.items():
            spec = ((cx - reach, cy - reach, cx + reach, cy + reach), 'C')
            score, bright, center = self._mark(img, 'cmp_' + d.lower(), spec)
            if score >= COMPASS_THRESHOLD and bright > COVERED_BRIGHT:
                out[d] = center
        return out

    def portal_label(self, img):
        score, bright, center = self._mark(img, 'lbl_portal', LBL_PORTAL_REGION)
        return center if score >= SCREEN_THRESHOLD and bright > COVERED_BRIGHT else None

    def npc_bubble(self, img):
        score, bright, center = self._mark(img, 'npc_bubble', NPC_BUBBLE_REGION)
        return center if score >= NPC_BUBBLE_MATCH and bright > COVERED_BRIGHT else None

    def morale(self, img):
        return self.morale_reader.read(img)

    def topbar_ok(self, img):
        white = lambda im: (im.min(axis=2) > TOPBAR_WHITE).astype(np.float32)
        x0, y0, x1, y1 = region(img, TOPBAR_REGION)
        res = cv2.matchTemplate(white(img[y0:y1, x0:x1]), white(self.t['topbar']), cv2.TM_CCOEFF_NORMED)
        _, score, _, (x, y) = cv2.minMaxLoc(res)
        ax, ay = point(img, TOPBAR_AT)
        return score >= TOPBAR_MATCH and abs(x + x0 - ax) <= 3 and abs(y + y0 - ay) <= 3

    @staticmethod
    def auto_icon(img):
        """White strokes of the Auto icon; it turns while Auto is on."""
        x0, y0, x1, y1 = region(img, AUTO_ICON)
        return (img[y0:y1, x0:x1].min(axis=2) > TOPBAR_WHITE).astype(np.float32)

    def battle_auto_off_point(self, img):
        score, white, center = self.battle_auto_icon.locate(img, region(img, BATTLE_AUTO_REGION))
        self.scores['battle_auto_off'] = score, white
        return center if score >= BATTLE_AUTO_THRESHOLD and white > BATTLE_AUTO_WHITE else None

    def area2_label_pin(self, img):
        score, _, (x, y) = self._mark(img, 'map_area2_label', MAP_LABEL_REGION)
        return (x + AREA2_PIN_DX, y + AREA2_PIN_DY) if score >= MAP_LABEL_MATCH else None

    def pin_reached(self, img, at, match=PIN_MATCH):
        """A white pin means reached; returns None for a grey or missing pin."""
        tmpl = self.t['map_pin']
        th, tw = tmpl.shape[:2]
        x0, y0 = at[0] - tw // 2 - PIN_SEARCH, at[1] - th // 2 - PIN_SEARCH
        reg = (max(0, x0), max(0, y0), min(img.shape[1], x0 + tw + 2 * PIN_SEARCH),
               min(img.shape[0], y0 + th + 2 * PIN_SEARCH))
        score, (x, y) = self.best(img, tmpl, reg)
        bright = img[y:y + th, x:x + tw].mean() / max(1.0, tmpl.mean())
        self.scores['map_pin'] = score, bright
        if score < match or bright < PIN_BRIGHT:
            return None
        return x + tw // 2, y + th // 2

    def pin_covered(self, img, at):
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
        """Returns a point to tap only with the Area 2 label, a white pin in place and no direction button over it."""
        self.scores.pop('map_pin', None)
        a2 = self.area2_label_pin(img)
        pin = None if a2 is None else self.pin_reached(img, (a2[0] + START_PIN_DX, a2[1] + START_PIN_DY),
                                                        START_PIN_MATCH)
        return None if pin is None or self.pin_covered(img, pin) else pin

    def waypoint_confirm(self, img):
        return self._match(img, 'pop_confirm', POP_CONFIRM_REGION)

    def camp_bubbles(self, img):
        """Returns [(x, y)] from left to right."""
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
        """`topic` is the button centre on the base frame, already shifted by its anchor."""
        dx = layout(img)[ANCHORS['C']]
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
        self.topic_arrows = []
        for topic in CAMP_TOPICS:
            at = point(img, topic)
            self.topic_arrows.append(self.up_arrows(img, at))
            if self.topic_arrows[-1] == 3:
                return at
        return None

    def skip_point(self, img):
        score, bright, center = self._mark(img, 'skip_btn', SKIP_CORNER_REGION)
        return center if score >= SCREEN_THRESHOLD and bright > COVERED_BRIGHT else None

    def skip_tutorial_point(self, img):
        score, bright, center = self._mark(img, 'skip_tutorial', SKIP_TUTORIAL_REGION)
        return center if score >= SCREEN_THRESHOLD and bright > COVERED_BRIGHT else None

    def tap_close_point(self, img):
        tmpl = self.t['tap_close']
        score, (x, y) = self.best(img, tmpl, region(img, TAP_CLOSE_REGION))
        self.scores['tap_close'] = score, None
        if score < SCREEN_THRESHOLD:
            return None
        th, tw = tmpl.shape[:2]
        return x + tw // 2, y + th // 3

    def retry_free(self, img):
        return self._match(img, 'retry_free', RETRY_FREE_REGION)

    def retry_pop_free(self, img):
        return self._match(img, 'retry_pop_free', RETRY_POP_FREE_REGION)

    def leave_ok(self, img):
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
    mode: str = MODES[0]
    auto_restore: bool = False
    source: str = ''
    adb_serial: str = ''
    emulator_choice: list = None

    def __post_init__(self):
        self.labyrinth_id = RELEASE_LABYRINTH
        self.follow_guide = True
        if self.mode not in MODES:
            self.mode = MODES[0]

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
    screen: str | None = None

    def start_over(self, now):
        self.tapped_at, self.offered, self.screen = now, Shown(), None


class Loss:
    """`since`, `tapped_at` in loss_time(), `looked_at` in game_time()."""

    def __init__(self, now, looked_at):
        self.since = self.tapped_at = now
        self.looked_at = looked_at
        self.clear = 0.0

    def look(self, now, in_sight):
        if in_sight:
            self.clear += min(now - self.looked_at, LONGEST_REST)
        self.looked_at = now


class LabyrinthBot(RunWaits, RunLog):
    t, BotError, StopRequested = staticmethod(t), BotError, StopRequested
    # Read only by log lines.
    _seen, _seen_at = 'nothing', 0.0
    _last_tap, _open_tap, _unanswered, _held = None, None, None, None
    _noted = None
    elsewhere_secs = 0.0    # how long the last action waited over another screen before it gave up
    _morale_unread = False
    way_sign = ''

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
        self.stand = Stand(None, 0.0)
        self.in_battle, self.battle_started = False, 0.0
        self.battle_auto_at, self.battle_auto_streak, self.battle_auto_taps = 0.0, 0, 0
        self.watching = self.disconnected = False
        self.loss = self.message_since = None
        self.reset_entry()
        self.route = routes.RouteTracker(routes.ROUTES[(RELEASE_LABYRINTH, RELEASE_AREA)])
        self.result = None
        self.outcome = None
        self._pause = threading.Event()
        self.started = None
        self._still_wake_at = -WAKE_COOLDOWN
        self._diag_buf = DiagBuffer(RECENT_FRAMES, RECENT_EVERY)
        os.makedirs(LOGS, exist_ok=True)
        self.run_id = f'{datetime.now():%Y%m%d_%H%M%S}'
        self.logfile = os.path.join(LOGS, f'run_{self.run_id}.log')

    def reset_entry(self):
        """Everything that holds for one entry into the maze: the free Retry, the camp, taps counted so far."""
        self.camped = self.exiting = self.leaving = self.retried = False
        self.retry_tapped, self.confirm_taps, self.confirm_tapped_at = False, 0, 0.0
        self.question_gone_since = self.defeat_since = self.assign_since = None
        self.portal_taps, self.portal_tapped_at, self.portal_stood = 0, 0.0, False
        self.way_taps, self.way_tapped_at = 0, 0.0
        self.way_before, self.way_resumed, self.way_unsure, self.pending_move = None, False, False, False
        self.team_selected = self.entered = self.left_labyrinth = self.pin_tapped = False
        self.loading, self.entry_check, self.auto_checked = None, True, 0.0
        self.map_looks = 0
        self.tent_fails, self.tent_at = 0, None
        self.camp_skipped, self.camp_hero_x = [], None
        self.npc_checked, self.talk_warned, self.talk_sent = None, False, False

    def see(self, img):
        """vision.screen(img), with a log line when the screen changed. Only for the newest picture."""
        s = self.vision.screen(img)
        if s != self._seen:
            tap, before = self._open_tap, self._seen_at
            self._open_tap, self._seen, self._seen_at = None, s, self._picture_at
            self.trace(lambda: f'screen {self._screen_name(s, img)} ' + (
                f'{(self._seen_at - tap[1]) * 1000:.0f} ms after {tap[0]}' if tap
                else f'after {(self._seen_at - before) * 1000:.0f} ms'))
        return s

    def _screen_name(self, s, img):
        return f'popup {self.vision.popup(img)}' if s == 'popup' else s or 'unknown'

    def trace_new(self, name, state, text):
        """A line only when `state` differs from the last one noted under `name`."""
        self._noted = self._noted or {}
        if self._noted.get(name) != state:
            self._noted[name] = state
            self.trace(text)

    def _tapped(self, name, x, y, age, nth, most):
        self._end_held()
        self._last_tap, self._unanswered = (name, time.time(), nth, most), None
        self._open_tap = self._last_tap
        self.trace(lambda: f'tap {name} ({x:.0f}, {y:.0f}){f" try {nth}/{most}" if nth else ""} '
                           f'picture={age * 1000:.0f} ms: sent')

    def _held_back(self, name, why):
        """`why` is a function. The same button held back again and again is counted, not repeated."""
        self._last_tap = None
        if self._held and self._held[0] == name:
            self._held[1] += 1
            return
        self._end_held()
        self._held = [name, 1, time.time()]
        self.trace(lambda: f'tap {name} held back: {why()}')

    def _end_held(self):
        held, self._held = self._held, None
        if held and held[1] > 1:
            self.trace(lambda: f'tap {held[0]} was held back {held[1]} times in {time.time() - held[2]:.1f} s')

    def no_answer(self, name, secs, nth=0, most=TAPS):
        """One line for each tap, however often the caller looks again."""
        if self._unanswered != (name, nth):
            self._unanswered = name, nth
            self.trace(lambda: f'no answer to {name} in {secs:.1f} s{f", try {nth}/{most}" if nth else ""}, '
                               f'{self._diag_buf.still()}')

    def _score(self, name):
        score, bright = self.vision.scores[name]
        return f'score={score:.2f} bright={bright:.2f}'

    def trace_diag(self, code):
        def text():
            img, v = self._image, self.vision
            if img is None:
                return f'[diag] {code} no picture'
            v.scores.clear()
            s = v.screen(img)
            best = sorted(v.scores.items(), key=lambda item: -item[1][0])[:5]
            if s == 'explore':
                v.scores.clear()
                v.compass(img)
                best += v.scores.items()
            return (f'[diag] {code} frame={img.shape[1]}x{img.shape[0]} screen={self._screen_name(s, img)} '
                    f'{self.place_text()}'
                    + ''.join(f' {n}={score:.2f}' + ('' if bright is None else f'*{bright:.2f}')
                              for n, (score, bright) in best))
        self.trace(text)

    def place(self):
        """How far the run is, for the log."""
        return {'route': f'{self.route.index}/{self.route.total}'}

    def progress(self):
        """(line, share of the bar) for the window; called on its thread."""
        return (t('exiting'), 1.0) if self.exiting else (t('exploring', steps=self.steps), 0.0)

    def place_text(self):
        return ' '.join(f'{name}={value}' for name, value in self.place().items())

    def stop(self):
        self._stop.set()

    def save_debug(self, img, tag):
        path = os.path.join(LOGS, f'{datetime.now():%Y%m%d_%H%M%S}_{tag}.png')
        if img is not None:
            imwrite(path, img)
        return path

    def _restore_emulator(self, on_done):
        restore_emulator(self.win, on_done)

    @property
    def loss_since(self):
        return self.loss.since if self.loss else None

    def grab(self):
        img = super().grab()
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
        now, loss = self.loss_time(), self.loss
        self.message_since = self.message_since or now
        shown = now - self.message_since
        if loss:
            loss.look(self.game_time(), False)
            loss.clear = 0.0
        if shown < LOOP_SLEEP:
            return
        if loss and now - loss.since > CONNECTION_WAIT:
            self.no_connection(img)
        if not loss or now - loss.tapped_at >= CONNECTION_TAP_EVERY:
            if loss and self.message_since <= loss.tapped_at:
                self.no_answer('reconnect', now - loss.tapped_at)
            self.pause(0)
            if not self.click((CONNECTION_TAP, 'C'), self.vision.is_connection_error, 'reconnect', strict=False,
                              look=self.picture):
                self.message_since = None
                return
            self.loss = loss or Loss(self.loss_time(), self.game_time())
            self.loss.tapped_at = self.loss_time()
        elif shown < GONE_HOLD:
            return
        if not self.disconnected:
            self.disconnected = True
            self.log(t('log_connection_lost'), 'warn')
        raise ConnectionLost()

    def watch_loss(self, in_sight):
        self.loss.look(self.game_time(), in_sight)
        if self.loss.clear >= SAME_LOSS:
            self.loss = None

    def start_afresh(self):
        now = self.game_time()
        self.stand = Stand(None, now)
        self.portal_taps = self.way_taps = self.map_looks = 0
        self.way_resumed = self.pending_move
        self.unsettled_since = self.camp_empty_since = self.skip_since = None
        self.defeat_since = self.question_gone_since = None
        if self.loading:
            self.loading.start_over(now)

    def click(self, at, check, what, strict=True, spread=TAP_OFFSET, look=None, nth=0, most=TAPS, why=None):
        """Taps only if `check(frame)` passes on a frame captured right before. Stop pressed at any time before the
        button goes down also prevents the tap. `at`: a base frame point, or a (point, anchor) constant shifted by the
        layout of that frame. `nth`, `most`, `why` are for the log: number of this tap, its limit, and a function that
        says why the check failed."""
        name = what.removeprefix('what_')
        img = self.picture_for_tap(name, check, look)
        if not check(img):
            self._held_back(name, why or (lambda: f'check failed, screen={self._seen or "unknown"}'))
            if not strict:
                return False
            raise self.failure('err_screen_changed', img, 'screen_changed', what=shown_name(what))
        bx, by = point(img, at) if isinstance(at[1], str) else at
        if self.cfg.tap_offset:
            bx, by = tap_random.jitter(bx, by, spread)
        age = time.time() - self._picture_at
        self._tap_img = img
        hold = tap_random.hold_s(self.cfg.tap_delay, shop=False)
        if hold is not None:
            self.win.click(bx, by, hold=hold, before_down=self.check_stop)
        else:
            self.win.click(bx, by, before_down=self.check_stop)
        self._tapped(name, bx, by, age, nth, most)
        if look is None:
            self.tapped_button(name)
        return True

    def drag(self, start, end, check, what):
        """Like click(): only if `check(frame)` passes on a frame captured right before, never once Stop was pressed."""
        img = self.picture_for_tap(what, check)
        if not check(img):
            self._held_back(what, lambda: f'check failed, screen={self._seen or "unknown"}')
            return False
        age = time.time() - self._picture_at
        self.win.drag(*start, *end, before_down=self.check_stop)
        self._tapped(what, *start, age, 0, 0)
        self.tapped_button(what)
        return True

    def pause(self, base):
        wait = tap_random.delay_s(self.cfg.tap_delay, shop=False, base=base)
        if wait > 0:
            self._stop.wait(wait)

    def covered_by_window(self, img):
        return self.see(img) == 'popup' and self.vision.popup(img) == 'other'

    def known_screen(self, img):
        s = None if self.covered_by_window(img) else self.see(img)
        return None if s == 'connection' else s

    def wait_answer(self, offered, answered, overdue=None, unanswered=None, started=None, wait=ANSWER_WAIT):
        started = started or self.game_time()
        shown, elsewhere, recovered = Shown(), Shown(), False
        while True:
            img = self.grab()
            if answered(img):
                return img
            now = self.game_time()
            here = offered(img)
            if shown.look(now, here) and self.waited(shown.since) >= wait:
                if self._last_tap:
                    name, tapped_at, nth, most = self._last_tap
                    self.no_answer(name, time.time() - tapped_at, nth, most)
                    state, fresh = self._recover_if_frozen(name, recovered)
                    if state == 'resumed':
                        recovered = True
                        if answered(fresh):
                            return fresh
                        shown = Shown()
                        continue
                return unanswered and unanswered(img)
            if elsewhere.look(now, not here) >= ELSEWHERE_WAIT:
                self.trace(f'another screen for {ELSEWHERE_WAIT:.0f} s')
                self.elsewhere_secs = ELSEWHERE_WAIT
                return None
            if now - started >= UNKNOWN_WAIT:
                self.trace(f'neither answered nor still for {UNKNOWN_WAIT:.0f} s')
                return overdue and overdue(img)
            time.sleep(0.1)

    def gone(self, still, hold=GONE_HOLD, tapped_on=None, since=None):
        """True once `still` stays false for `hold` s or another known screen shows; False if true after ANSWER_WAIT s.
        `tapped_on`: screen at the tap; that screen (a fading popup) does not count as another one.
        `since`: `still` has been false since then; if it turns true again, return False at once."""
        tapped = self.game_time()
        while since is not None or self.waited(tapped) < ANSWER_WAIT:
            img = self.grab()
            if still(img):
                since = None
            else:
                now = self.game_time()
                since = since or now
                s = self.known_screen(img)
                if s not in (None, 'explore', tapped_on) or now - since >= hold:
                    return True
            time.sleep(0.05)
        return False

    def act(self, at, still, what, spread=TAP_OFFSET, settle=SETTLE_DEFAULT, hold=GONE_HOLD, check=None, on_tap=None):
        """Taps until `still` turns false, at most TAPS times, then stops the run; True when the old screen is gone.
        `check` gates each tap on the frame right before it (default `still`).
        `on_tap` runs once, right after the first tap actually sent."""
        check = check or still
        seen = {}

        def click_check(img):
            seen['screen'], seen['still'] = self.see(img), still(img)
            return check(img)

        self.pause(settle)
        taps, tapped_at, recovered = 0, 0.0, False
        while taps < TAPS:
            if taps:
                self.pause(0)
            if self.click(at, click_check, what, strict=False, spread=spread, nth=taps + 1):
                if not taps and on_tap:
                    on_tap()
                taps, tapped_at = taps + 1, self.game_time()
                left = self.gone(still, hold, seen['screen'])
            elif not taps or seen['still']:
                return False
            elif self.game_time() - tapped_at >= UNKNOWN_WAIT:
                break
            else:
                left = self.gone(still, hold, seen['screen'], since=self.game_time())
            if left:
                return True
            name = what.removeprefix('what_')
            self.no_answer(name, self.game_time() - tapped_at, taps)
            state, fresh = self._recover_if_frozen(name, recovered)
            if state == 'resumed':
                recovered = True
                if not still(fresh):
                    return True
        raise self.failure('err_stuck', self.grab(), 'stuck', what=shown_name(what), n=taps)

    def on_screen(self, name):
        return lambda im: self.see(im) == name

    def on_other_screen(self, name):
        return lambda im: self.known_screen(im) not in (None, name)

    def on_popup(self, kind):
        return lambda im: self.vision.popup(im) == kind

    def pass_clear(self):
        """CLEAR after Stop Exploring is enough proof the Area is done. Do not require the mission check mark: on a
        replayed Area the mission shows grey without one."""
        is_clear, stand, recovered = self.on_screen('clear'), self.stand, False
        while True:
            if self.wait_for(lambda im: not is_clear(im), ANSWER_WAIT if stand.taps else CLEAR_FIRST, stand.at) is not None:
                return
            if stand.taps:
                self.no_answer('clear', self.game_time() - stand.at, stand.taps)
                state, fresh = self._recover_if_frozen('clear', recovered)
                if state == 'resumed':
                    recovered = True
                    if not is_clear(fresh):
                        return
            if stand.taps >= TAPS or self.stands_too_long():
                self.stop_on_screen('clear', self.grab())
            self.pause(0)
            if self.click(CLEAR_TAP, is_clear, 'clear', strict=False, nth=stand.taps + 1):
                stand.tapped(self.game_time())

    def close_popups(self, img):
        v, stand, recovered = self.vision, self.stand, False
        is_popup = self.on_screen('tap_close')
        at = v.tap_close_point(img) if stand.place else None
        if at and max(abs(a - b) for a, b in zip(at, stand.place)) > 8:
            stand.start_over(self.game_time())
        while True:
            if stand.taps:
                if self.wait_for(lambda im: not is_popup(im), ANSWER_WAIT, stand.at) is not None:
                    return
                self.no_answer('Tap to close', self.game_time() - stand.at, stand.taps)
                state, fresh = self._recover_if_frozen('Tap to close', recovered)
                if state == 'resumed':
                    recovered = True
                    if not is_popup(fresh):
                        return
            if stand.taps >= TAPS or self.stands_too_long():
                self.stop_on_screen('tap_close', self.grab())
            self.pause(SETTLE_DEFAULT if stand.taps else SETTLE_POPUP)
            img = self.grab()
            at = v.tap_close_point(img) if is_popup(img) else None
            if at is None:
                return
            if self.click(at, is_popup, 'Tap to close', strict=False, nth=stand.taps + 1):
                stand.tapped(self.game_time(), at)

    def stands_too_long(self):
        return self.game_time() - self.stand.since > UNKNOWN_WAIT

    def stop_on_screen(self, screen, img):
        key = {'clear': 'err_clear_stuck', 'tap_close': 'err_popup_stuck'}.get(screen)
        if key:
            raise self.failure(key, img, f'stuck_{screen}')
        raise self.failure('err_static', img, f'stuck_{screen}', secs=f'{UNKNOWN_WAIT:.0f}')

    def read_morale(self):
        """The morale box animates when the number changes: two reads in a row must match."""
        last = None
        for _ in range(6):
            value = self.vision.morale(self.grab())
            if value is not None and value == last:
                if value != self.morale:
                    self.trace(f'Morale {self.morale} -> {value}')
                    self.morale = value
                    self.on_update(self)
                self._morale_unread = False
                return value
            last = value
            self._stop.wait(0.15)
        if not self._morale_unread:
            self._morale_unread = True
            self.trace(f'Morale not read in 6 looks, last look {last}, keeping {self.morale}')
        return None

    def handle_popup(self, img):
        kind = self.vision.popup(img)
        still = self.on_popup(kind)
        if kind == 'camping' and self.cfg.camp and not self.camped and not self.exiting:
            if self.act(POPUP_CONFIRM, still, 'Confirm', on_tap=lambda: self.log(t('log_camp'))):
                self.camped = True
        elif kind == 'waypoint' and self.pin_tapped and self.vision.waypoint_confirm(img):
            if self.act(POPUP_CONFIRM, still, 'Confirm', check=lambda im: still(im) and self.vision.waypoint_confirm(im),
                        on_tap=self.teleporting):
                self.pin_tapped = False
        elif kind == 'portal' and self.may_leave():
            self.portal_taps = 0
            if self.act(POPUP_CONFIRM, still, 'Stop Exploring', on_tap=lambda: self.log(t('log_portal'))):
                self.left_labyrinth = True
        else:
            if self.wait_for(lambda im: not still(im), FADE_WAIT) is not None:
                return
            self.act(POPUP_CANCEL, still, 'Cancel', on_tap=lambda: self.step(t('log_popup_cancel', kind=kind)))

    def teleporting(self):
        self.log(t('log_waypoint'))

    def may_leave(self):
        return self.exiting or self.route.done

    def unknown_popup(self, img):
        raise self.failure('err_unknown_popup', img, 'unknown_popup')

    def no_connection(self, img):
        raise self.failure('err_connection', img, 'connection')

    def stable_compass(self, options):
        """Returns the latest (frame, buttons, stable?)."""
        v = self.vision
        since = self.game_time()
        deadline = since + JUNCTION_WAIT
        while True:
            self._stop.wait(0.15)
            img = self.grab()
            now = v.compass(img) if self.see(img) == 'explore' else {}
            if set(now) != set(options):
                options, since = now, self.game_time()
            need = JUNCTION_STABLE_SINGLE if len(options) == 1 else JUNCTION_STABLE
            if options and self.game_time() - since >= need:
                return img, options, True
            if self.game_time() > deadline:
                return img, options, False

    def junction_unsettled(self, img):
        raise self.failure('err_junction_unsettled', img, 'stuck_junction', secs=f'{UNKNOWN_WAIT:.0f}')

    def route_unexpected(self, img, ways, expected):
        raise self.failure('err_route_unexpected', img, 'route_unexpected', dirs=routes.dirs_text(ways), expected=expected)

    def settled(self, options):
        """(frame, buttons) once they stand still, or None; stops the run after UNKNOWN_WAIT s of changes."""
        img, options, stable = self.stable_compass(options)
        if not options or not stable:
            if not self.unsettled_since:
                self.trace(f'direction buttons not settled in {JUNCTION_WAIT:.0f} s, last look: '
                           f'{"".join(options) or "none"}')
            self.unsettled_since = self.unsettled_since or self.game_time()
            if self.game_time() - self.unsettled_since > UNKNOWN_WAIT:
                self.junction_unsettled(img)
            return None
        self.unsettled_since = None
        return img, options

    def camps(self, morale):
        """Taps the camp button when it is time; True when this look is used up."""
        if (self.cfg.camp and not self.camped and morale is not None and morale <= self.cfg.camp_morale
                and self.tent_fails < TAPS and self.tent_at != self.steps):
            self.trace(f'camping: Morale={morale} limit={self.cfg.camp_morale}')
            self.tap_tent()
            return True
        return False

    def at_junction(self, img, options):
        v, route = self.vision, self.route
        stop = self.settled(options)
        if stop is None:
            return
        img, options = stop
        if not self.confirm_move(img, options):
            return
        if route.done:
            self.portal_room(img, options)
            return
        step = self.choose(img, options)
        morale = self.read_morale()
        if self.camps(morale):
            return
        if step.talk:
            bubble = v.npc_bubble(img)
            self.trace_new('bubble', (route.index, bubble is not None), lambda: (
                f'{step.npc} bubble {"seen" if bubble else "not seen"}: {self._score("npc_bubble")} limit={NPC_BUBBLE_MATCH}'))
            if route.wants_talk(bubble is not None):
                self.talk(bubble)
                return
            if bubble is not None and not self.talk_warned:
                self.talk_warned = True
                if self.talk_sent:
                    self.log(t('log_npc_no_new_talk', what=step.npc, n=routes.TALK_TRIES))
                else:
                    self.trace(f'{step.npc}: bubble never held still for a tap, going on')
        self.log(t('log_route_step', n=route.index + 1, total=route.total, dir=step.go))
        self.go(step.go, options, morale)

    def confirm_move(self, img, options):
        """Settles whether the direction tapped last moved the team. False: that took another look, start over."""
        route = self.route
        if not self.pending_move or route.done:
            return True
        moved_on = route.moved_on(options, lambda: self.vision.portal_label(img) is not None)
        if moved_on:
            self.trace(f'route step {route.index + 1}: move confirmed at the next junction')
            self.advance_route()
        elif moved_on is False:
            if self.way_resumed and self.resumed_move(options) is not False:
                return False
            self.pending_move = False
        return True

    def choose(self, img, options):
        """The step to take at this stop. Taps nothing; stops the run when the buttons do not fit the route."""
        route = self.route
        try:
            step = route.check(options)
        except routes.RouteUnexpected as e:
            self.route_unexpected(img, e.ways, routes.dirs_text(e.expected or ()))
        if step.npc and self.npc_checked != route.index:
            self.npc_checked = route.index
            name = self.vision.npc_name(img)
            if name != _title_text_key(step.npc):
                self.trace(f'route step {route.index + 1}: expected NPC {step.npc}, read {name!r}'
                           + (f' ({_ocr_problem})' if _ocr_problem else ''))
        return step

    def tap_tent(self):
        """One camp button tap per junction; with no popup, try again at a later junction, at most TAPS taps per run."""
        in_maze = self.on_screen('explore')
        self.pause(0)
        self.click(TENT, in_maze, 'camp', strict=False, spread=(8, 8), nth=self.tent_fails + 1)
        img = self.wait_answer(in_maze, self.on_other_screen('explore'))
        if img is not None and self.see(img) == 'popup':
            return
        self.tent_fails, self.tent_at = self.tent_fails + 1, self.steps
        self.log(t('log_tent_unavailable'), 'warn')

    def skipped_tap(self, what):
        """A skipped tap (pre-tap check failed) does not count as a tap. Returns True once the same target has been
        skipped for more than UNKNOWN_WAIT s in a row."""
        if self.skip_since is None or self.skip_since[0] != what:
            self.skip_since = (what, self.game_time())
        return self.game_time() - self.skip_since[1] > UNKNOWN_WAIT

    def talk(self, bubble):
        v, route = self.vision, self.route
        name = route.step.npc or 'NPC'
        why = []

        def same_bubble(live):
            if self.see(live) != 'explore' or v.popup(live) is not None:
                why[:] = ['screen changed']
                return False
            now, (x, y) = v.npc_bubble(live), bubble
            why[:] = ['bubble gone' if now is None else f'bubble moved ({now[0] - x:+.0f}, {now[1] - y:+.0f})']
            return now is not None and abs(now[0] - x) <= 8 and abs(now[1] - y) <= NPC_BOB

        while bubble is not None:
            first = not route.talk_tries
            self.pause(SETTLE_DEFAULT)
            if not self.click((bubble[0] + NPC_TAP_DX, min(BASE_H - 30, bubble[1] + NPC_TAP_DY)), same_bubble, name,
                              strict=False, spread=(6, 6), nth=route.talk_tries + 1, most=routes.TALK_TRIES,
                              why=lambda: why[0]):
                if self.skipped_tap(name):
                    self.skip_since = None
                    route.talked()
                return
            self.skip_since = None
            self.talk_sent = True
            route.talked()
            if first:
                self.log(t('log_talk_npc'))
            answer = self.wait_answer(same_bubble, lambda im: self.known_screen(im) is not None and not same_bubble(im),
                                      wait=NPC_WAKE_WAIT if first else ANSWER_WAIT)
            if answer is not None or not first:
                return
            bubble = v.npc_bubble(self.grab())

    def resumed_move(self, options):
        self.way_resumed, self.way_tapped_at = False, self.game_time()
        moved = self.moved(options, self.way_before)
        if moved == 'battle':
            self.way_resumed = self.way_unsure = True
        elif moved:
            self.advance_route()
        self.trace(f'direction tapped before the connection was lost: moved {moved}')
        return moved

    def go(self, d, options, before):
        """The run goes on only when the team really moved (compass gone, morale changed or a battle).
        `before`: morale just read at this junction. The tap count carries over re-entries until the team moves."""
        v = self.vision

        def same(im):
            return self.see(im) == 'explore' and set(v.compass(im)) == set(options)

        while True:
            if self.way_taps < TAPS:
                self.pause(SETTLE_DEFAULT)
                if not self.click(options[d], same, d, strict=False, spread=COMPASS_SPREAD, nth=self.way_taps + 1,
                                  why=lambda: f'direction buttons changed, screen={self._seen or "unknown"}'):
                    if self.skipped_tap(d):
                        self.junction_unsettled(self.grab())
                    return
                self.skip_since = None
                self.way_taps, self.way_tapped_at = self.way_taps + 1, self.game_time()
            self.pending_move, self.way_unsure, self.way_before = True, False, before
            moved = self.moved(options, before)
            if moved is None:
                return
            if moved:
                if moved != 'battle':
                    self.trace(f'team moved {(self.game_time() - self.way_tapped_at) * 1000:.0f} ms after {d}: '
                               f'{self.way_sign}')
                    self._open_tap = None
                self.advance_route()
                return
            self.no_answer(d, self.game_time() - self.way_tapped_at, self.way_taps)
            state, _ = self._recover_if_frozen(d, False)
            if state == 'resumed':
                continue
            if self.way_taps >= TAPS:
                self.way_shut(d)
                return

    def way_shut(self, d):
        raise self.failure('err_stuck', self.grab(), 'stuck', what=d, n=TAPS)

    def advance_route(self):
        self.route.advance()
        self.left_stop()

    def left_stop(self):
        self.pending_move = self.way_unsure = False
        self.skip_since = None
        self.way_taps = 0
        self.steps += 1
        self.on_update(self)

    def battle_joined(self):
        if self.pending_move and not self.way_unsure and not self.route.done:
            self.trace(f'route step {self.route.index + 1}: move confirmed by a battle')
            self.advance_route()

    def watch_last_leg(self, img):
        if self.pending_move and self.route.last_leg and self.vision.portal_label(img) is not None:
            self.trace('route: last move confirmed by the Clear Portal label')
            self.advance_route()

    def moved(self, options, before):
        """True: moved (compass gone for MOVE_HOLD s, or morale changed); 'battle'; False: compass still shown after
        ANSWER_WAIT s; None: another screen, or covered over ELSEWHERE_WAIT s.
        Stops if the compass keeps flickering more than UNKNOWN_WAIT s after the tap."""
        v = self.vision
        walking_since = None
        standing, covered = Shown(), Shown()
        while True:
            img = self.grab()
            s = self.known_screen(img)
            now = self.game_time()
            if s == 'battle':
                return 'battle'
            if s not in (None, 'explore'):
                return None
            compass = {}
            if s == 'explore':
                morale = v.morale(img)
                if before is not None and morale is not None and morale != before:
                    self.way_sign = f'Morale {before} -> {morale}'
                    return True
                compass = v.compass(img)
                walking_since = None if compass else walking_since or now
                if walking_since and now - walking_since >= MOVE_HOLD:
                    self.way_sign = 'direction buttons gone'
                    return True
            if standing.look(now, bool(compass)) and self.waited(standing.since) >= ANSWER_WAIT:
                return False
            if covered.look(now, s is None) >= ELSEWHERE_WAIT:
                self.elsewhere_secs = ELSEWHERE_WAIT
                return None
            if now - self.way_tapped_at >= UNKNOWN_WAIT:
                self.junction_unsettled(img)
            time.sleep(0.05)

    def portal_room(self, img, options):
        if self.vision.portal_label(img) is None:
            img = self.wait_for(lambda im: self.vision.portal_label(im) is not None, PORTAL_WAIT)
            if img is None:
                self.trace(lambda: f'Clear Portal label not seen in {PORTAL_WAIT:.0f} s: {self._score("lbl_portal")} '
                                   f'limit={SCREEN_THRESHOLD}')
                self.route_unexpected(self.grab(), options, 'Clear Portal')
        self.tap_portal(img)

    def tap_portal(self, img):
        v = self.vision
        x, y = v.portal_label(img)
        why = []

        def same_portal(live):
            if self.see(live) != 'explore' or v.popup(live) is not None:
                why[:] = ['screen changed']
                return False
            now = v.portal_label(live)
            why[:] = ['label gone' if now is None else f'label moved ({now[0] - x:+.0f}, {now[1] - y:+.0f})']
            return now is not None and abs(now[0] - x) <= 8 and abs(now[1] - y) <= LABEL_BOB

        if self.portal_taps >= TAPS and self.portal_stood:
            raise self.failure('err_stuck', img, 'stuck', what='Clear Portal', n=TAPS)
        if self.portal_taps < TAPS:
            self.read_morale()
            self.pause(SETTLE_DEFAULT)
            if not self.click((x, min(BASE_H - 30, y + LABEL_TAP_DY)), same_portal, 'Clear Portal', strict=False,
                              spread=(10, 10), nth=self.portal_taps + 1, why=lambda: why[0]):
                if self.skipped_tap('Clear Portal'):
                    self.portal_unsettled(self.grab())
                return
            self.skip_since = None
            self.portal_taps, self.portal_tapped_at, self.portal_stood = self.portal_taps + 1, self.game_time(), False
            self.step(t('log_object', what=t('obj_lbl_portal')))
        self.wait_answer(lambda im: v.portal_label(im) is not None, self.on_other_screen('explore'),
                         self.portal_unsettled, self.portal_unanswered, self.portal_tapped_at)

    def portal_unanswered(self, img):
        self.portal_stood = True

    def portal_unsettled(self, img):
        raise self.failure('err_target_moving', img, 'stuck', what=t('obj_lbl_portal'), secs=f'{UNKNOWN_WAIT:.0f}')

    def handle_defeat(self, img):
        v = self.vision
        if self.retried and self.wait_for(lambda im: self.see(im) != 'defeat', FADE_WAIT) is not None:
            return
        self.defeat_since = self.defeat_since or self.game_time()
        free = v.retry_free(img)
        self.trace_new('retry', (free, self.defeat_since), lambda: (
            f'Retry {"free" if free else "not free"}: {self._score("retry_free")} limit={SCREEN_THRESHOLD}, '
            f'already used={self.retried}'))
        if free and not self.retried:
            self.retry()
        else:
            leaving = self.leaving
            self.leave()
            if self.leaving and not leaving and not self.retried:
                self.save_debug(img, 'retry_not_free')
        if self.defeat_since and self.game_time() - self.defeat_since > UNKNOWN_WAIT:
            raise self.failure('err_static', img, 'stuck_defeat', secs=f'{UNKNOWN_WAIT:.0f}')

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
            return (self.see(live) == 'defeat' and v.leave_ok(live)
                    and (self.retried or not v.retry_free(live)))

        def tapped():
            self.defeat_since = None
            if not self.leaving:
                self.leaving = True
                self.log(t('log_leave_paid' if self.retried else 'log_leave_no_free_retry'), 'warn')

        self.act(LEAVE, can_leave, 'Leave', spread=LEAVE_SPREAD, settle=SETTLE['mvp'], on_tap=tapped)

    def handle_retry_popup(self, img):
        """Confirm only if the tool just tapped a "Free" Retry and Confirm reads "Free"; else Cancel and stop
        (never spend Skystone)."""
        v = self.vision
        still = self.on_screen('retry_popup')
        v.scores.pop('retry_pop_free', None)
        if not (self.retry_tapped and not self.retried and v.retry_pop_free(img)):
            self.watching = False
            self.trace(lambda: f'Retry question refused: opened by the tool={self.retry_tapped}, '
                               f'already used={self.retried}, Free limit={SCREEN_THRESHOLD} '
                               + (self._score('retry_pop_free') if 'retry_pop_free' in v.scores else 'not looked at'))
            self.act(RETRY_POP_CANCEL, still, 'Cancel', spread=RETRY_POP_CANCEL_SPREAD)
            raise self.failure('err_retry_not_free', img, 'retry_not_free')

        if self.confirm_taps and self.waited(self.confirm_tapped_at) < ANSWER_WAIT:
            return
        if self.confirm_taps:
            self.no_answer('Confirm (Free)', self.game_time() - self.confirm_tapped_at, self.confirm_taps)
            state, img = self._recover_if_frozen('Confirm (Free)', False)
            if state == 'resumed' and not still(img):
                return
        if self.confirm_taps >= TAPS:
            raise self.failure('err_stuck', img, 'stuck', what='Confirm (Free)', n=TAPS)
        self.pause(SETTLE_DEFAULT)
        if not self.click(RETRY_POP_CONFIRM, lambda im: still(im) and v.retry_pop_free(im), 'Confirm (Free)',
                          strict=False, spread=RETRY_POP_CONFIRM_SPREAD, nth=self.confirm_taps + 1):
            return
        self.confirm_taps, self.confirm_tapped_at = self.confirm_taps + 1, self.game_time()
        self.question_gone_since = None
        after = self.wait_for(lambda im: not still(im), ANSWER_WAIT)
        if after is None or self.known_screen(after) is None:
            return
        self.free_retry_used()
        self.wait_for(lambda im: self.see(im) != 'defeat', FADE_WAIT)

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
            self.question_gone_since = self.question_gone_since or self.game_time()
            if self.game_time() - self.question_gone_since >= GONE_HOLD:
                self.free_retry_used()

    def head_for_exit(self, img):
        """Turn Auto off before opening the map so the team does not walk back into the old fight."""
        v = self.vision
        if v.portal_label(img) is not None:
            self.tap_portal(img)
            return
        self.pin_tapped = False
        self.set_auto(False)
        self.log(t('log_open_map'))
        self.act(MINIMAP_TAP, self.on_screen('explore'), 'what_minimap', spread=(6, 6))

    def handle_map(self, img):
        """Tap the initial portal pin only if white and not under a direction button; tap only, never drag.
        Pin not seen: stop without tapping."""
        v = self.vision
        is_map = self.on_screen('map')
        if not self.exiting:
            self.act(MAP_CLOSE, is_map, 'Close')
            return
        pin = v.start_pin(img)
        self.map_looks += 1
        self.trace(lambda: f'starting waypoint {"found" if pin else "not usable"}, look {self.map_looks}/{TAPS}: label '
                           f'{self._score("map_area2_label")} limit={MAP_LABEL_MATCH}'
                           + (f', pin {self._score("map_pin")} limits={START_PIN_MATCH}, {PIN_BRIGHT}'
                              if 'map_pin' in v.scores else ''))
        if pin is None or self.map_looks > TAPS:
            raise self.failure('err_no_exit', img, 'no_exit')

        def same_pin(live):
            now = v.start_pin(live) if is_map(live) else None
            return now is not None and abs(now[0] - pin[0]) <= 4 and abs(now[1] - pin[1]) <= 4

        self.pause(SETTLE_DEFAULT)
        if not self.click(pin, same_pin, 'starting waypoint', strict=False, spread=(4, 4), nth=self.map_looks):
            return
        self.pin_tapped = True
        if self.wait_answer(is_map, self.on_other_screen('map')) is None:
            self.pin_tapped = False
            self.log(t('log_pin_no_popup'), 'warn')
            self.act(MAP_CLOSE, is_map, 'Close')

    def tap_battle_auto(self, at):
        self.wait_pointer()
        pointer_moved = self._cursor_moved
        if not self.battle_auto_stays_off():
            self._held_back('battle Auto', lambda: 'the off icon was not seen in every picture')
            return False
        self.pause(0)
        return self.click(
            at, lambda im: self._cursor_moved == pointer_moved and self.vision.battle_auto_off_point(im) is not None,
            'battle Auto', strict=False, spread=BATTLE_AUTO_SPREAD, nth=self.battle_auto_taps + 1, most=BATTLE_AUTO_TAPS,
            why=lambda: 'the icon turned or the mouse moved')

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

    def auto_spinning(self, ok):
        """None when the pictures do not agree. The turning icon looks the same again about every 0.5 s, so the gaps are
        random and a still icon must match every earlier picture. Ends at once when the button is not in sight."""
        icons, changes, most = [self.vision.auto_icon(self.grab())], [], 0.0
        for _ in range(AUTO_GAPS):
            self._stop.wait(random.uniform(*AUTO_GAP))
            img = self.grab()
            if not ok(img):
                return None
            icon = self.vision.auto_icon(img)
            apart = [key_diff(icon, old) or 0.0 for old in icons]
            icons.append(icon)
            changes.append(apart[-1])
            most = max(most, *apart)
            if sum(change >= AUTO_SPIN for change in changes) == 2:
                break
        spins = True if sum(change >= AUTO_SPIN for change in changes) == 2 else False if most < AUTO_SPIN else None
        self.trace_new('auto', spins, lambda: f'Auto {({True: "on", False: "off"}).get(spins, "unsure")}: icon change='
                                              f'{", ".join(f"{change:.3f}" for change in changes)} limit={AUTO_SPIN}')
        return spins

    def set_auto(self, on):
        ok = lambda im: self.see(im) == 'explore' and self.vision.topbar_ok(im)
        if not ok(self.grab()) or self.auto_spinning(ok) is not (not on) or not ok(self.grab()):
            return False
        self.pause(0)
        tapped = self.click(AUTO_BTN, ok, 'Auto', strict=False, spread=(3, 3))
        if tapped:
            self._open_tap = None
            self.log(t('log_auto_on' if on else 'log_auto_off'))
        self._stop.wait(0.8)
        return tapped

    def entry_auto_on(self):
        deadline = self.game_time() + ENTRY_TOPBAR_WAIT
        while self.game_time() < deadline and not self.vision.topbar_ok(self.grab()):
            self._stop.wait(0.2)
            self.check_stop()
        for _ in range(2):
            if not self.set_auto(True):
                break
        self.auto_checked = self.game_time()

    def handle_camp(self, s, img):
        v = self.vision
        self.camped = True
        if s == 'camp_scene':
            bubbles = v.camp_bubbles(img)
            if not bubbles:
                self.camp_empty_since = self.camp_empty_since or self.game_time()
                if self.game_time() - self.camp_empty_since > STILL_WAIT:
                    raise self.failure('err_camp_no_talk', img, 'camp_no_talk', secs=f'{STILL_WAIT:.0f}')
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
            self.click((x, y + CAMP_BUBBLE_DY), self.on_screen('camp_scene'), 'hero', strict=False,
                       spread=(6, 6))
            self.wait_answer(self.on_screen('camp_scene'), self.on_other_screen('camp_scene'))
        elif s == 'camp_topic':
            self.pause(0.4)
            img = self.grab()
            at = v.camp_topic(img)
            if at is None:
                self.trace(lambda: f'camp topics: up arrows={v.topic_arrows} needed=3')
                self.log(t('log_no_good_topic'), 'warn')
                if self.camp_hero_x is not None:
                    self.camp_skipped.append(self.camp_hero_x)
                self.act(CAMP_TOPIC_BACK, self.on_screen('camp_topic'), 'Back', spread=(6, 4))
                return
            self.act(at, self.on_screen('camp_topic'), 'what_topic', spread=(20, 6))
        else:
            self.pause(0.4)
            self.click(DIALOG_TAP, self.on_screen('camp_dialog'), 'dialogue', strict=False, spread=(30, 10))
            self._stop.wait(0.5)

    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    @staticmethod
    def _small(img):
        return cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (240, 135), interpolation=cv2.INTER_AREA).astype(
            np.int16)

    def _require_labyrinth(self, img, screen):
        """Safety: OCR must read Tirel Castle in Chaos and Hall of Silence, else stop before any tap. Do not trust the
        settings: only this one Area is supported."""
        actual = self.vision.labyrinth_id(img, screen) if screen in LABYRINTH_TITLE_REGIONS else None
        area_ok = actual == RELEASE_LABYRINTH and self.vision.area_ok(img, screen)
        names = getattr(self.vision, 'names_read', None)
        self.trace_new('names', names, lambda: f'read on {screen}: ' + ' '.join(
            f'{kind}={text!r}' + (f' ({problem})' if problem else '') for kind, (text, problem) in names.items()))
        if not area_ok:
            if actual in LABYRINTH_CHOICES and actual != RELEASE_LABYRINTH:
                raise stop_error('err_labyrinth_mismatch', LabyrinthMismatch,
                                 expected=LABYRINTH_CHOICES[RELEASE_LABYRINTH], actual=LABYRINTH_CHOICES[actual])
            raise stop_error('err_labyrinth_unverified', expected=t('route_scope'))
        return actual

    def _entry_offer(self, img, screen):
        return (self.vision.labyrinth_title_key(img, screen), self.vision.area_key(img, screen),
                self.vision.team_power_key(img) if screen == 'team' else None)

    def _verified_offer(self, img, screen):
        deadline = self.game_time() + TITLE_REREAD
        while True:
            try:
                self._require_labyrinth(img, screen)
                offer = self._entry_offer(img, screen)
                if offer[0] is None or offer[1] is None:
                    raise stop_error('err_labyrinth_unverified', expected=t('route_scope'))
                return offer
            except LabyrinthMismatch:
                raise
            except BotError:
                if self.game_time() > deadline:
                    raise
            self._stop.wait(0.3)
            self.check_stop()
            img = self.grab()
            if self.see(img) != screen:
                if self._team_opened(img):
                    return None
                raise stop_error('err_entry_screen_changed')

    def _team_opened(self, img):
        return self.team_selected and self.see(img) == 'team'

    def _same_names(self, live, screen, offer):
        return (same_key(self.vision.labyrinth_title_key(live, screen), offer[0])
                and same_key(self.vision.area_key(live, screen), offer[1]))

    def _may_enter(self, live, screen, offer):
        """The names on the picture right before the tap must be the ones just read. The same names can look different (an
        ADB picture among smaller window pictures, rewards glowing behind them): read that picture again, and any other
        name stops the run."""
        if self.see(live) != screen:
            raise stop_error('err_entry_screen_changed')
        if not self._same_names(live, screen, offer):
            self.trace(lambda: f'names look different before the tap, reading again: limit={TITLE_KEY_DIFF} '
                               f'title={key_diff(offer[0], self.vision.labyrinth_title_key(live, screen))} '
                               f'area={key_diff(offer[1], self.vision.area_key(live, screen))}')
            self._require_labyrinth(live, screen)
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

        self.click(TEAM_START, check, 'Start', nth=1)
        self.entered, self.entry_check = True, True
        self.loading = StartPressed(tapped[0], self.game_time())
        self.log(t('log_wait_entry'))

    def _start_offered(self, live):
        offer = self.loading.offer
        return (self.vision.screen(live) == 'team' and self._same_names(live, 'team', offer)
                and same_key(self.vision.team_power_key(live), offer[2], TEAM_POWER_DIFF))

    def _wait_entry(self, img, s):
        start, now = self.loading, self.game_time()
        start.screen = s
        offered = self._start_offered(img)
        shown = start.offered.look(now, offered)
        waited = now - start.tapped_at
        if waited < UNKNOWN_WAIT:
            if not shown or self.waited(start.offered.since) < ANSWER_WAIT:
                return
            self.no_answer('Start', waited, start.taps)
            state, fresh = self._recover_if_frozen('Start', False)
            if state == 'resumed' and not self._start_offered(fresh):
                return
            if start.taps < TAPS:
                self.pause(0)
                if self.click(TEAM_START, self._start_offered, 'Start', strict=False, nth=start.taps + 1):
                    start.taps, start.tapped_at, start.offered = start.taps + 1, self.game_time(), Shown()
                return
        raise self.failure('err_team_entry_timeout', img, 'entry')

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
        """Back on the Area list. The outcome follows Retry / Leave, not the loss count: one loss can count twice when the
        team walks straight back into the old fight."""
        if self.leaving:
            if self.retried:
                raise Finished('done_lost_twice', 'failed')
            raise Finished('done_lost_no_free_retry', 'failed')
        if self.exiting:
            raise Finished('done_lost_left', 'stopped')
        if not self.route.done:
            raise Finished('err_route_not_finished', 'failed')
        raise Finished('done_exit', battles=self.battles, morale=self.morale)

    def _loop(self):
        deadline = self.game_time() + TITLE_REREAD
        while True:
            img = self.grab()
            first = self.see(img)
            if first in ('area_select', 'team', 'auto_assign'):
                break
            if self.game_time() > deadline:
                raise self.failure('err_not_ready', img, 'not_ready')
            self._stop.wait(0.3)
        if first != 'auto_assign':
            deadline = self.game_time() + TITLE_REREAD
            while True:
                try:
                    self._require_labyrinth(img, first)
                    break
                except LabyrinthMismatch:
                    raise
                except BotError:
                    if self.game_time() > deadline:
                        raise
                self._stop.wait(0.3)
                self.check_stop()
                img = self.grab()
                first = self.see(img)
                if first not in ('area_select', 'team'):
                    raise self.failure('err_not_ready', img, 'not_ready')
        self.log(t('route_scope'))
        self.watching = True
        while True:
            self.start_afresh()
            try:
                self._play()
            except ConnectionLost:
                self._stop.wait(LOOP_SLEEP)

    def _play(self):
        v = self.vision
        clock = self.game_time
        away = self.paused_secs
        ref, raw_ref, still_since, known_at = None, None, clock(), clock()
        explore_since = None
        tutorial_at, tutorial_shown, tutorial_taps = None, Shown(), 0
        while True:
            img = self.grab()
            if self.paused_secs != away:
                away, ref = self.paused_secs, None
                self.unsettled_since, self.camp_empty_since = None, None
            s = self.see(img)
            message = s == 'connection'
            s = None if message else s
            strange = self.covered_by_window(img)
            known = s is not None and not strange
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
                ref, raw_ref, still_since = None, None, clock()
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
                raise self.failure('err_battle_timeout', img, 'battle_timeout', mins=f'{self.cfg.battle_timeout_min:g}')
            if (known and not self.in_battle and self.stands_too_long()
                    and (s in ANSWERING_SCREENS or s == 'explore' and self.exiting)):
                self.stop_on_screen(s, img)
            if s == 'skip':
                self.step(t('log_skip_button'))
                self.act(v.skip_point(img), self.on_screen('skip'), 'Skip', spread=STORY_SPREAD)
            elif s == 'story_skip':
                self.act(SKIP_CONFIRM, self.on_screen('story_skip'), 'Confirm')
            elif s == 'tutorial':
                if tutorial_at is None or tutorial_secs >= ANSWER_WAIT:
                    if tutorial_at is not None:
                        self.no_answer('Skip Tutorial', clock() - tutorial_at, tutorial_taps)
                        state, fresh = self._recover_if_frozen('Skip Tutorial', False)
                        if state == 'resumed' and not self.on_screen('tutorial')(fresh):
                            tutorial_at, tutorial_taps = None, 0
                            continue
                    if tutorial_taps >= TAPS:
                        raise self.failure('err_stuck', img, 'stuck', what='Skip Tutorial', n=TAPS)
                    if tutorial_at is None:
                        self.log(t('log_skip_tutorial'))
                    self.pause(SETTLE_DEFAULT)
                    if self.click(v.skip_tutorial_point(img), self.on_screen('tutorial'), 'Skip Tutorial',
                                  strict=False, spread=STORY_SPREAD, nth=tutorial_taps + 1):
                        tutorial_at, tutorial_shown, tutorial_taps = clock(), Shown(), tutorial_taps + 1
            elif strange:
                if clock() - known_at > UNKNOWN_WAIT:
                    self.unknown_popup(img)
            elif s == 'popup':
                self.handle_popup(img)
            elif s == 'auto_assign':
                if self.assign_since is None:
                    self.assign_since = clock()
                    self.log(t('log_set_team'), 'warn')
                elif clock() - self.assign_since > AUTO_ASSIGN_WAIT:
                    raise self.failure('err_assign_timeout', img, 'auto_assign', secs=f'{AUTO_ASSIGN_WAIT:.0f}')
            elif self.assign_since is not None and s is None:
                known_at = clock()
                if clock() - self.assign_since > AUTO_ASSIGN_WAIT:
                    raise self.failure('err_assign_timeout', img, 'auto_assign', secs=f'{AUTO_ASSIGN_WAIT:.0f}')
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
                    self.battle_joined()
                auto_wait = BATTLE_AUTO_AGAIN if self.battle_auto_streak else BATTLE_AUTO_EVERY
                if self.battle_auto_taps < BATTLE_AUTO_TAPS and clock() - self.battle_auto_at >= auto_wait:
                    self.battle_auto_at = clock()
                    at = v.battle_auto_off_point(img)
                    self.battle_auto_streak = self.battle_auto_streak + 1 if at else 0
                    if at and self.battle_auto_streak >= 2:
                        self.trace_new('battle Auto', (self.battles, self.losses, self.battle_auto_taps), lambda: (
                            f'battle Auto off: {self._score("battle_auto_off")} '
                            f'limits={BATTLE_AUTO_THRESHOLD}, {BATTLE_AUTO_WHITE}'))
                        if self.tap_battle_auto(at):
                            self._open_tap = None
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
                self.watch_last_leg(img)
                options = v.compass(img)
                if options:
                    explore_since = None
                    if self.pause_point():
                        continue
                    self.at_junction(img, options)
                elif self.may_leave() and v.portal_label(img) is not None:
                    self.tap_portal(img)
                else:
                    explore_since = explore_since or clock()
                    if clock() - explore_since > UNKNOWN_WAIT:
                        raise self.failure('err_static', img, 'stuck_explore', secs=f'{UNKNOWN_WAIT:.0f}')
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
                    if self.pause_point():
                        continue
                self._select_team(img)
            elif s == 'team':
                if self.left_labyrinth:
                    self._finish()
                if self.entered:
                    raise self.failure('err_team_again', img, 'team_again')
                self._press_start(img)
            elif self.disconnected:
                if clock() - still_since > STILL_WAIT if self.in_battle else self.loss_time() - self.loss.since > CONNECTION_WAIT:
                    self.no_connection(img)
            else:
                if tutorial_at is not None and clock() - tutorial_at > STILL_WAIT:
                    self.unknown_popup(img)
                if clock() - still_since >= IDLE_FROZEN_CHECK and clock() - self._still_wake_at >= WAKE_COOLDOWN:
                    frozen, reason = is_picture_frozen(self.win, raw_ref, img)
                    if frozen:
                        woke = wake_frozen_window(self.win, self.cfg.auto_restore, reason, self.log, t('log_auto_woke'))
                        if woke or reason is None:
                            self._still_wake_at = clock()
                if self.in_battle:
                    known_at = still_since
                if clock() - known_at > UNKNOWN_WAIT:
                    raise self.failure('err_static' if self.in_battle else 'err_unknown_screen', img, 'unknown_screen',
                                       secs=f'{UNKNOWN_WAIT:.0f}')
            if known:
                known_at, self.elsewhere_secs = clock() - self.elsewhere_secs, 0.0
            self._stop.wait(BATTLE_SLEEP if s == 'battle' else LOOP_SLEEP)

    def _run(self):
        keep_awake(True)
        self.started = datetime.now()
        self._seen_at = time.time()
        failed, code = False, ''
        try:
            prepare_emulator(self.win, self.cfg.auto_restore, self.log, t, restore_emulator, 'log_auto_restored',
                             trace_fn=self.trace)
            self._loop()
        except Finished as e:
            self.outcome, self.result, code = e.outcome, str(e), e.code
            self.log(self.result, {'done': 'done', 'stopped': 'warn'}.get(e.outcome, 'error'))
            if e.outcome == 'failed':
                self.trace_stop(e)
        except StopRequested:
            self.outcome, self.result, code = 'stopped', t('stopped'), 'stopped'
            self.log(self.result, 'warn')
        except BotError as e:
            self.outcome, self.result, code = 'failed', str(e), e.code
            self.log(self.result, 'error')
            self.trace_stop(e)
            failed = True
        except Exception as e:
            self.outcome, self.result, code = 'failed', t('err_unexpected', err=repr(e)), 'err_unexpected'
            self.log(self.result, 'error')
            self.trace_crash(e)
            self._on_crash(e)
            failed = True
        finally:
            try:
                self.win.release()
            except (OSError, pywintypes.error, BotError):
                pass
            self._end_held()
            if self.outcome == 'failed':
                self.trace_diag(code)
            if failed:
                folder = self._diag_buf.dump(os.path.join(DIAG, f'run_{self.run_id}'), DIAG, DIAG_KEEP_RUNS)
                if folder:
                    self.log(t('log_diag_saved', n=len(self._diag_buf.recent), folder=folder))
            elif self.outcome == 'stopped':
                self._diag_buf.dump(os.path.join(DIAG, f'stopped_{self.run_id}'), DIAG, DIAG_KEEP_RUNS, STOPPED_FRAMES)
            keep_awake(False)
            self.write_history()
            self.trace_end(self.outcome or 'failed', code, self.elapsed(), battles=self.battles, lost=self.losses,
                           **self.place(), morale=self.morale)
            self.on_update(self)

    def write_history(self):
        row = {'started': f'{self.started:%Y-%m-%d %H:%M:%S}',
               'minutes': f'{self.elapsed() / 60:.1f}',
               'battles': self.battles, 'morale': '' if self.morale is None else self.morale,
               'outcome': self.outcome or '', 'result': self.result or ''}
        history_ui.append_csv_history(
            HISTORY, HISTORY_FIELDS, row,
            on_pending=lambda p: self.log(t('log_history_pending', path=p), 'warn'))


def read_history(limit=200):
    return history_ui.read_csv_history(HISTORY, limit=limit)


def delete_history(rows):
    return history_ui.delete_csv_history_all(HISTORY, rows)


def restore_history(before, after):
    return history_ui.restore_csv_history_all(before, after)


class Recorder:
    """Only records frames while the user plays: never send any input to the game."""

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
