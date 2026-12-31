"""Safety: tap only on a recognised screen; on an unknown one stop and save the frame to logs/.
Purchase Energy: buy only with Leif (when the user enables it), never tap the Skystone option.
Coordinates are on the BASE_W x BASE_H (960x540) base frame."""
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
from enum import Enum

import cv2
import numpy as np
import win32api

from i18n import t
from adb_game import restore_emulator
import history_ui
from bot_base import (FROZEN_WAIT, IDLE_FROZEN_CHECK, WAKE_COOLDOWN, DiagBuffer, VisionMixin, WhiteIcon,
                      is_picture_frozen, prepare_emulator, recover_frozen_capture, wake_frozen_window)
from run_log import RunLog
import steam_window
import tap_random
from steam_window import BASE_H, BASE_W, CONNECTION_TAP, MIN_SHARP_W, imread, imwrite, keep_awake  # noqa: F401
from base_layout import MAX_CONTENT_W, BaseEmuWindow, layout, load_frame, shift_pt, shift_reg, to_base  # noqa: F401

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get('ARKYSUITE_DATA') or ROOT
ASSETS = os.path.join(ROOT, 'assets')
LOGS = os.path.join(DATA, 'logs')
CALIB = os.path.join(DATA, 'calib')
SETTINGS = os.path.join(DATA, 'settings.json')

READY_TITLE_REGION = (0, 0, 140, 60)
START_REGION = (775, 462, 920, 528)
START_BTN = (845, 495)
INV_TITLE_REGION = (335, 130, 625, 205)
INV_BUTTONS_REGION = (220, 330, 740, 418)
CONN_UNLOCK_TITLE_REGION = (335, 110, 625, 185)
CONN_UNLOCK_OK_REGION = (380, 345, 580, 430)
CONN_UNLOCK_OK = (480, 388)
STORY_TEAM_REGION = (105, 52, 300, 96)
STORY_TEAM_SLOTS_REGION = (130, 180, 500, 410)
STORY_TEAM_YELLOW_PX = 500
STORY_TEAM_NOT_FULL_LOOKS = 3
BATTLE_AUTO_REGION = (805, 0, 885, 60)
BATTLE_AUTO_THRESHOLD = 0.88
BATTLE_AUTO_WHITE = 0.85
BATTLE_AUTO_EVERY = 10.0
BATTLE_AUTO_AGAIN = 1.2
BATTLE_AUTO_SPREAD = (6, 6)
BATTLE_AUTO_STILL = 0.6
BATTLE_AUTO_STILL_FRAMES = 5
BATTLE_AUTO_STILL_GAP = (0.05, 0.15)
BATTLE_AUTO_SLOW_LOOK = 0.45
BATTLE_AUTO_SLOW_GAP = (0.05, 0.40)
PE_SUBTITLE_REGION = (258, 154, 706, 214)
PE_BUTTONS_REGION = (298, 377, 666, 448)
PE_LEIF_REGION = (278, 223, 378, 314)
PE_STONE_REGION = (491, 223, 592, 314)
PE_LEIF_BOX = (286, 231, 458, 327)
PE_STONE_DX = 215
PE_LEIF_OPTION = (373, 273)
PE_LEIF_OWNED = (295, 309, 450, 325)
OWNED_CHANGED_LEVEL = 48
OWNED_CHANGED_PX = 3
PE_CANCEL = (400, 413)
PE_BUY = (560, 413)
CLEAR_REGION = (362, 293, 607, 378)
CLEAR_TOP_REGION = (362, 169, 607, 264)
CLEAR_TAP = (696, 249)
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
STAGE_READY_REGION = (765, 457, BASE_W, BASE_H)
STAGE_ICONS_REGION = (586, 452, 766, BASE_H)
STAGE_READY = (843, 497)
STAGE_TITLE_REGION = (70, 162, 243, 185)  # 1-line stage title band (number + name).
STAGE_CLEARED_REGION = (44, 176, 74, 206)  # Green checkmark badge on bottom-right of selected stage circle.
STAGE_BELOW_THRESHOLD = 22.0
STAGE_BELOW_CENTERS_X = (40, 44, 48, 51)
STAGE_BELOW_CENTERS_Y = (248, 250, 252, 254)
STAGE_BELOW_RING_PTS = (
    (17, 0, 21, 0), (17, 3, 21, 4), (16, 6, 20, 7), (15, 8, 18, 10), (13, 11, 16, 13), (11, 13, 13, 16),
    (9, 15, 11, 18), (6, 16, 7, 20), (3, 17, 4, 21), (0, 17, 0, 21), (-3, 17, -4, 21), (-6, 16, -7, 20),
    (-8, 15, -10, 18), (-11, 13, -13, 16), (-13, 11, -16, 13), (-15, 8, -18, 10), (-16, 6, -20, 7), (-17, 3, -21, 4),
    (-17, 0, -21, 0), (-17, -3, -21, -4), (-16, -6, -20, -7), (-15, -8, -18, -10), (-13, -11, -16, -13), (-11, -13, -13, -16),
    (-9, -15, -11, -18), (-6, -16, -7, -20), (-3, -17, -4, -21), (0, -17, 0, -21), (3, -17, 4, -21), (6, -16, 7, -20),
    (9, -15, 11, -18), (11, -13, 13, -16), (13, -11, 16, -13), (15, -9, 18, -11), (16, -6, 20, -7), (17, -3, 21, -4),
)
STAGE_CHANGED_DIFF = 8.0
STAGE_CHANGED_LEVEL = 48
STAGE_CHANGED_PX = 15
STAGE_TITLE_DOUBTS = 3
STAGE_NEXT_WAIT = 1.5
LOOK_AGAIN = 0.25
QUICK_REGION = (775, 452, BASE_W, BASE_H)
QUICK_TOGGLE = (926, 497)
QUICK_SPREAD = (8, 8)
FRIEND_TITLE_REGION = (397, 94, 567, 170)
FRIEND_TEXT_REGION = (298, 159, 666, 234)
FRIEND_BUTTONS_REGION = (288, 353, 676, 443)
FRIEND_CANCEL = (400, 396)
TAP_CLOSE_REGION = (248, 119, 716, 528)
RANK_UP_REGION = (415, 130, 545, 200)
RANK_UP_TAP = (478, 520)
RANK_UP_SPREAD = (6, 4)
SKIP_CORNER_REGION = (636, 0, BASE_W, 90)
SKIP_TUTORIAL_REGION = (800, 0, BASE_W, 55)
QUICK_MENU_CLOSE_REGION = (895, 0, BASE_W, 55)
QUICK_MENU_MARK_REGION = (810, 410, 955, 475)
QUICK_MENU_SPREAD = (6, 6)
STORY_SPREAD = (8, 6)
SKIP_TEXT_REGION = (308, 208, 656, 279)
SKIP_BUTTONS_REGION = (298, 303, 666, 388)
SKIP_CONFIRM = (560, 345)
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
CONNECTION_WAIT = 60.0
CONNECTION_TAP_EVERY = 5.0

SCREEN_THRESHOLD = 0.75
ICON_THRESHOLD = 0.80
COVERED_BRIGHT = 0.7
BORDER_ON = 140
ANSWER_WAIT = 3.0
TAPS = 3
SETTLE = {'result': 0.8}
SETTLE_RESULT_TO_STAGE = 1.0
SETTLE_DEFAULT = 0.10
GONE_HOLD = 0.6
GONE_HOLD_STATE = {'ready': 1.0, 'story_team': 1.5, 'result': 0.8, 'skip': 0.3, 'story_skip': 0.3}
STORY_TEAM_LEFT_HOLD = 2.0
CLEAR_FIRST = 0.35
POPUP_MOVED = 6
LOOP_SLEEP = 0.1
BATTLE_SLEEP = 0.8
UNKNOWN_LIMIT = 60.0
STATIC_LIMIT = 30.0
STILL_DIFF = 2.0
COVERED_LIMIT = 15.0
BETWEEN_BATTLES = ('ready', 'story_team', 'try_again', 'supporter', 'stage', 'quick')
MIN_CONTENT_W = 720
POINTER_STILL = 1.0
POINTER_TIMEOUT = 10.0
ENERGY_PER_LEIF = 80
TAP_DELAY = (tap_random.TOOL_DELAY[0], tap_random.TOOL_DELAY[1])
TAP_HOLD = (tap_random.TOOL_HOLD[0], tap_random.TOOL_HOLD[1])
TAP_OFFSET = tap_random.TAP_OFFSET
HISTORY = os.path.join(LOGS, 'history.csv')
RECENT_FRAMES, RECENT_EVERY = 30, 0.5
LOG_WAIT = 2.0
LOG_UNKNOWN = 1.0
DIAG = os.path.join(LOGS, 'diag')
DIAG_KEEP_RUNS = 5
STOPPED_FRAMES = 3
HISTORY_FIELDS = ['started', 'minutes', 'battles', 'target', 'leif', 'outcome', 'result', 'mode']

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass


class RunEnd(Exception):
    """`code` names the reason in the log: the i18n key of the message."""

    def __init__(self, message, code='-'):
        super().__init__(message)
        self.code = code


class BotError(RunEnd):
    pass


class StopRequested(Exception):
    pass


class Finished(RunEnd):
    pass


class PopupLeft(Exception):
    pass


class BuyAnswer(Enum):
    PROVEN = 'proven'
    STILL_OFFERED = 'still_offered'
    NOT_PROVEN = 'not_proven'


EmuWindow = BaseEmuWindow


class GameWindow(steam_window.GameWindow):
    NO_RECT_ERROR = 'err_no_rect'

    def error(self, key):
        return BotError(t(key), key)


@dataclass
class EnergyPopup:
    leif_icon: float
    stone_icon: float
    leif_border: float
    stone_border: float

    @property
    def layout_ok(self):
        return self.leif_icon >= ICON_THRESHOLD and self.stone_icon >= ICON_THRESHOLD

    @property
    def leif_selected(self):
        """True only when Leif is surely selected: layout matches, Leif box border is lit, Skystone box is not."""
        return self.layout_ok and self.leif_border >= BORDER_ON and self.stone_border < BORDER_ON

    def __str__(self):
        return (f'leif_icon={self.leif_icon:.2f} stone_icon={self.stone_icon:.2f} limit={ICON_THRESHOLD} '
                f'leif_border={self.leif_border:.0f} stone_border={self.stone_border:.0f} limit={BORDER_ON}')


class Vision(VisionMixin):
    SCREEN_THRESHOLD = SCREEN_THRESHOLD
    COVERED_BRIGHT = COVERED_BRIGHT
    NAMES = ('ready_title', 'start_btn', 'start_quest_btn',
             'inv_title', 'inv_buttons', 'conn_unlock_title', 'conn_unlock_ok', 'story_team_badge',
             'battle_auto_off',
             'pe_subtitle', 'pe_leif', 'pe_stone', 'pe_buttons',
             'clear_text', 'clear_text_top', 'result_confirm', 'result_details', 'try_again', 'leave_lobby', 'supporter_title',
             'select_team', 'tap_close', 'rank_up', 'stage_ready', 'stage_view_story', 'stage_icons', 'stage_cleared', 'supporter_ready_heart',
             'quick_btn', 'quick_toggle_on', 'friend_title', 'friend_text', 'friend_buttons',
             'skip_btn', 'skip_tutorial', 'skip_text', 'skip_buttons',
             'quick_menu_close', 'quick_menu_mark',
             'clear_portal', 'clear_portal_title', 'clear_portal_buttons', 'dir_n', 'dir_w', 'dir_e', 'dir_s')
    LEFT_MARKS = (('ready_title', READY_TITLE_REGION), ('story_team_badge', STORY_TEAM_REGION),
                  ('leave_lobby', LEAVE_LOBBY_REGION), ('supporter_title', SUPPORTER_TITLE_REGION))
    CENTRE_MARKS = (('inv_title', INV_TITLE_REGION), ('inv_buttons', INV_BUTTONS_REGION),
                    ('conn_unlock_title', CONN_UNLOCK_TITLE_REGION), ('conn_unlock_ok', CONN_UNLOCK_OK_REGION),
                    ('pe_subtitle', PE_SUBTITLE_REGION), ('pe_buttons', PE_BUTTONS_REGION),
                    ('clear_text', CLEAR_REGION), ('clear_text_top', CLEAR_TOP_REGION), ('tap_close', TAP_CLOSE_REGION),
                    ('rank_up', RANK_UP_REGION),
                    ('friend_title', FRIEND_TITLE_REGION), ('friend_text', FRIEND_TEXT_REGION),
                    ('friend_buttons', FRIEND_BUTTONS_REGION), ('skip_text', SKIP_TEXT_REGION),
                    ('skip_buttons', SKIP_BUTTONS_REGION), ('clear_portal', CLEAR_PORTAL_REGION),
                    ('clear_portal_title', CLEAR_PORTAL_TITLE_REGION), ('clear_portal_buttons', CLEAR_PORTAL_BUTTONS_REGION))
    RIGHT_MARKS = (('start_btn', START_REGION), ('start_quest_btn', START_REGION), ('result_confirm', RESULT_CONFIRM_REGION),
                   ('result_details', RESULT_DETAILS_REGION), ('try_again', TRY_AGAIN_REGION),
                   ('select_team', SELECT_TEAM_REGION), ('supporter_ready_heart', SUPPORTER_READY_HEART_REGION),
                   ('stage_ready', STAGE_READY_REGION), ('stage_view_story', STAGE_READY_REGION),
                   ('stage_icons', STAGE_ICONS_REGION), ('quick_btn', QUICK_REGION), ('quick_toggle_on', QUICK_REGION),
                   ('skip_btn', SKIP_CORNER_REGION), ('skip_tutorial', SKIP_TUTORIAL_REGION),
                   ('quick_menu_close', QUICK_MENU_CLOSE_REGION), ('quick_menu_mark', QUICK_MENU_MARK_REGION))
    auto_seen = 0.0, 0.0

    def __init__(self):
        self.t = {}
        for name in self.NAMES:
            img = imread(os.path.join(ASSETS, f'{name}.png'))
            if img is None:
                raise FileNotFoundError(t('err_assets_missing', name=name))
            self.t[name] = img
        self.g_dir = {k: cv2.cvtColor(self.t[f'dir_{k.lower()}'], cv2.COLOR_BGR2GRAY) for k in FRIENDLY_DIR_REGIONS}
        self._tmean = {k: max(1.0, float(v.mean())) for k, v in self.t.items()}
        self._tmean_g_sq = max(1.0, float(self.t['start_quest_btn'][:, :, 1].mean()))
        self.battle_auto_icon = WhiteIcon(self.t['battle_auto_off'])

    def _locate(self, img, name, region):
        score, bright, (x, y, tw, th) = super()._locate(img, name, region)
        if name == 'start_quest_btn':
            # Normal Story stages use a darker green Start Quest button; compare its green channel so dimmed orange stays covered.
            patch = img[y:y + th, x:x + tw]
            g_mean = float(patch[:, :, 1].mean())
            if g_mean > float(patch[:, :, 2].mean()):
                bright = g_mean / self._tmean_g_sq
        return score, bright, (x, y, tw, th)

    def ready_state(self, img):
        """'ready': Ready screen uncovered; 'covered': Ready dimmed by a popup or wait spinner; None: another screen."""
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

    @staticmethod
    def is_connection_error(img):
        if img.shape[1] > BASE_W:
            dx_c = layout(img)[1]
            img = img[:, dx_c:dx_c + BASE_W]
        return steam_window.connection_error(img)

    def diagnose(self, img):
        """'mark=score/brightness' of the 5 best marks and of every other one that comes near the limit: a screen needs
        two marks, so the one that failed must show too."""
        scored = sorted(((*self._mark(img, name, shift_reg(region, dx, img.shape[1])), name)
                         for marks, dx in zip((self.LEFT_MARKS, self.CENTRE_MARKS, self.RIGHT_MARKS), layout(img))
                         for name, region in marks), reverse=True)
        return ' '.join(f'{name}={score:.2f}/b{bright:.2f}' for i, (score, bright, name) in enumerate(scored)
                        if i < 5 or score >= SCREEN_THRESHOLD - 0.15)

    def screen(self, img):
        """'covered' is a dimmed Ready screen, 'result' the MVP screen; None: in battle, transition or unknown."""
        dx_l, dx_c, dx_r = layout(img)
        bw = img.shape[1]
        if self.is_connection_error(img):
            return 'connection'
        popup = self.energy_popup_state(img)
        if popup:
            return popup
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
        if self.skip_tutorial_point(img):
            return 'skip_tutorial'
        if all(self.best(img, self.t[name], shift_reg(region, dx_c, bw))[0] >= SCREEN_THRESHOLD for name, region in (
                ('friend_title', FRIEND_TITLE_REGION), ('friend_text', FRIEND_TEXT_REGION),
                ('friend_buttons', FRIEND_BUTTONS_REGION))):
            return 'friend'
        if self.best(img, self.t['clear_portal_title'], shift_reg(CLEAR_PORTAL_TITLE_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD and \
                self.best(img, self.t['clear_portal_buttons'], shift_reg(CLEAR_PORTAL_BUTTONS_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD:
            return 'clear_portal_popup'
        if self.tap_close_point(img):
            return 'tap_close'
        if self.best(img, self.t['rank_up'], shift_reg(RANK_UP_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD:
            return 'rank_up'
        if self.quick_menu_close_point(img) and \
                self._bright_match(img, 'quick_menu_mark', shift_reg(QUICK_MENU_MARK_REGION, dx_r, bw)):
            return 'quick_menu'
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
                     'skip_tutorial', 'friend', 'clear_portal_popup', 'tap_close', 'rank_up', 'quick_menu', 'quick',
                     'ready_group', 'supporter', 'stage', 'result', 'try_again', 'clear', 'clear_portal', 'friendly_dir')
    _SCREEN_RANK = {name: i for i, name in enumerate(_SCREEN_ORDER)}

    def _match_only(self, img, state, dx_l, dx_c, dx_r, bw):
        if state == 'connection':
            return self.is_connection_error(img)
        if state == 'energy_popup':
            return bool(self.energy_popup_state(img))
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
        if state == 'skip_tutorial':
            return self.skip_tutorial_point(img) is not None
        if state == 'friend':
            return all(self.best(img, self.t[n], shift_reg(r, dx_c, bw))[0] >= SCREEN_THRESHOLD for n, r in (
                ('friend_title', FRIEND_TITLE_REGION), ('friend_text', FRIEND_TEXT_REGION),
                ('friend_buttons', FRIEND_BUTTONS_REGION)))
        if state == 'clear_portal_popup':
            return (self.best(img, self.t['clear_portal_title'], shift_reg(CLEAR_PORTAL_TITLE_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD
                    and self.best(img, self.t['clear_portal_buttons'], shift_reg(CLEAR_PORTAL_BUTTONS_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD)
        if state == 'tap_close':
            return self.tap_close_point(img) is not None
        if state == 'rank_up':
            return self.best(img, self.t['rank_up'], shift_reg(RANK_UP_REGION, dx_c, bw))[0] >= SCREEN_THRESHOLD
        if state == 'quick_menu':
            return (self.quick_menu_close_point(img) is not None
                    and self._bright_match(img, 'quick_menu_mark', shift_reg(QUICK_MENU_MARK_REGION, dx_r, bw)))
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
        """Checks `state` first (~1-2 ms once the screen is gone) and, only on a match, the screens that rank above it
        in screen(img), so the answer never differs from screen(img)."""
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
        elif state == 'energy_popup':
            return self.energy_popup_state(img) == state and not self.is_connection_error(img)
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
        """Red button text marks the way to Clear Portal, so that direction is preferred."""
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
        """A popup over the screen dims Skip, so only a bright button counts."""
        dx_r = layout(img)[2]
        score, bright, (x, y, tw, th) = self._locate(img, 'skip_btn', shift_reg(SKIP_CORNER_REGION, dx_r, img.shape[1]))
        if score < SCREEN_THRESHOLD or bright <= COVERED_BRIGHT:
            return None
        return x + tw // 2, y + th // 2

    def skip_tutorial_point(self, img):
        dx_r = layout(img)[2]
        score, bright, (x, y, tw, th) = self._locate(
            img, 'skip_tutorial', shift_reg(SKIP_TUTORIAL_REGION, dx_r, img.shape[1]))
        if score < SCREEN_THRESHOLD or bright <= COVERED_BRIGHT:
            return None
        return x + tw // 2, y + th // 2

    def quick_menu_close_point(self, img):
        dx_r = layout(img)[2]
        score, bright, (x, y, tw, th) = self._locate(
            img, 'quick_menu_close', shift_reg(QUICK_MENU_CLOSE_REGION, dx_r, img.shape[1]))
        if score < SCREEN_THRESHOLD or bright <= COVERED_BRIGHT:
            return None
        return x + tw // 2, y + th // 2

    def tap_close_point(self, img):
        dx_c = layout(img)[1]
        score, (x, y) = self.best(img, self.t['tap_close'], shift_reg(TAP_CLOSE_REGION, dx_c, img.shape[1]))
        if score < SCREEN_THRESHOLD:
            return None
        th, tw = self.t['tap_close'].shape[:2]
        return x + tw // 2, y + th // 2

    @staticmethod
    def story_team_yellow(img):
        x0, y0, x1, y1 = shift_reg(STORY_TEAM_SLOTS_REGION, layout(img)[1], img.shape[1])
        roi = img[y0:y1, x0:x1]
        b, g, r = roi[:, :, 0].astype(np.int16), roi[:, :, 1].astype(np.int16), roi[:, :, 2].astype(np.int16)
        return int(((r > 200) & (g > 180) & (r - b > 80) & (g - b > 60)).sum())

    def story_team_has_empty(self, img):
        return self.story_team_yellow(img) >= STORY_TEAM_YELLOW_PX

    def stage_cleared_score(self, img):
        return float(self.best(img, self.t['stage_cleared'],
                               shift_reg(STAGE_CLEARED_REGION, layout(img)[0], img.shape[1]))[0])

    def stage_cleared(self, img):
        return self.stage_cleared_score(img) >= SCREEN_THRESHOLD

    def battle_auto_off_point(self, img):
        dx_r = layout(img)[2]
        score, white, center = self.battle_auto_icon.locate(img, shift_reg(BATTLE_AUTO_REGION, dx_r, img.shape[1]))
        self.auto_seen = score, white
        return center if score >= BATTLE_AUTO_THRESHOLD and white > BATTLE_AUTO_WHITE else None

    def energy_popup_state(self, img):
        """'energy_popup': the popup; 'covered': popup dimmed by the wait spinner; None: no popup."""
        dx_c = layout(img)[1]
        bw = img.shape[1]
        s1, b1 = self._mark(img, 'pe_subtitle', shift_reg(PE_SUBTITLE_REGION, dx_c, bw))
        if s1 < SCREEN_THRESHOLD:
            return None
        s2, b2 = self._mark(img, 'pe_buttons', shift_reg(PE_BUTTONS_REGION, dx_c, bw))
        if s2 < SCREEN_THRESHOLD:
            return None
        return 'energy_popup' if min(b1, b2) > COVERED_BRIGHT else 'covered'

    @staticmethod
    def owned_leif(img):
        x0, y0, x1, y1 = shift_reg(PE_LEIF_OWNED, layout(img)[1], img.shape[1])
        return cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)

    @staticmethod
    def changed_px(a, b):
        return np.count_nonzero(cv2.absdiff(a, b) > OWNED_CHANGED_LEVEL)

    @staticmethod
    def same_number(a, b):
        return Vision.changed_px(a, b) < OWNED_CHANGED_PX

    @staticmethod
    def border(img, box):
        """Per edge: brightest line within ±6 px, then its 10th percentile along the edge (the border must be unbroken);
        returns the darkest of the 4 edges."""
        x0, y0, x1, y1 = box
        pad, inset = 6, 15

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


@dataclass
class Settings:
    runs: int = 10
    mode: str = 'repeat'
    buy_energy_with_leif: bool = False
    max_leif: int = 1
    battle_timeout_min: float = 10.0
    max_minutes: float = 0
    stop_hotkey: str = 'f8'
    theme: str = 'light'
    pin_game: bool = False
    tap_delay: bool = False
    tap_offset: bool = False
    auto_restore: bool = False
    auto_always_on: bool = False
    sound: bool = True
    tracker: bool = True
    app_pos: list = None
    tracker_pos: list = None
    language: str = 'en'
    source: str = ''
    adb_serial: str = ''
    emulator_choice: list = None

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


def small_gray(img):
    return cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (240, 135), interpolation=cv2.INTER_AREA).astype(np.int16)


def stage_title_gray(img):
    x0, y0, x1, y1 = shift_reg(STAGE_TITLE_REGION, layout(img)[0], img.shape[1])
    return cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY).astype(np.int16)


def stage_diff(title, before):
    return np.abs(title - before).mean()


def stage_changed_px(title, before):
    return int(np.count_nonzero(np.abs(title - before) > STAGE_CHANGED_LEVEL))


def stage_changed(title, before):
    return stage_diff(title, before) > STAGE_CHANGED_DIFF or stage_changed_px(title, before) >= STAGE_CHANGED_PX


def stage_below_score(img, left_offset=0):
    h, w = img.shape[:2]
    dx_l = layout(img)[0] + left_offset
    best = 0.0
    for cx in STAGE_BELOW_CENTERS_X:
        x = dx_l + cx
        if x - 21 < 0 or x + 21 >= w:
            continue
        for cy in STAGE_BELOW_CENTERS_Y:
            if cy - 21 < 0 or cy + 21 >= h:
                continue
            total = 0
            for dxi, dyi, dxo, dyo in STAGE_BELOW_RING_PTS:
                p1 = img[cy + dyi, x + dxi]
                p2 = img[cy + dyo, x + dxo]
                total += abs(int(p2[0]) - int(p1[0])) + abs(int(p2[1]) - int(p1[1])) + abs(int(p2[2]) - int(p1[2]))
            score = total / 108.0
            if score > best:
                best = score
    return best


def has_stage_below(img, left_offset=0):
    return stage_below_score(img, left_offset) >= STAGE_BELOW_THRESHOLD


class RepeatBot(RunLog):
    _seen, _seen_at, _unknown_since = 'start', 0.0, None
    _tapped, _tap_at, _held = None, 0.0, ('', 0.0)
    _picture_at, _no_picture_since = 0.0, None

    def __init__(self, window: GameWindow, settings: Settings, on_log=None, on_update=None, vision=None,
                 on_activity=None, on_crash=None):
        self.win = window
        self.adb = getattr(window, 'via_adb', False)
        self.cfg = settings
        self.vision = vision or Vision()
        self.on_log = on_log or (lambda msg, level: print(msg))
        self.on_update = on_update or (lambda bot: None)
        self._on_activity = on_activity
        self._on_crash = on_crash or (lambda error: None)
        self._battle_reported = False
        self._stop = threading.Event()
        self.thread = None
        self.runs_done = 0
        self.leif_used = 0
        self.result = None
        self.outcome = None
        self._cursor = None
        self._cursor_moved = 0.0
        self._pause = threading.Event()
        self.paused = False
        self.paused_secs = 0.0
        self.pause_start = None
        self.waiting = False
        self.waiting_reason = ''
        self._shift = 0.0
        self.started = None
        self._diag_buf = DiagBuffer(RECENT_FRAMES, RECENT_EVERY)
        self._recent = self._diag_buf.recent
        self._slow_logged_at = 0.0
        self._reconnected_at = None
        self._last_check = None
        self._last_img = None
        self._tap_img = None
        self._battle_wake_at = -WAKE_COOLDOWN
        self._purchase_unproven = False
        os.makedirs(LOGS, exist_ok=True)
        self.run_id = f'{datetime.now():%Y%m%d_%H%M%S}'
        self.logfile = os.path.join(LOGS, f'run_{self.run_id}.log')

    def _note_screen(self, screen, fighting=False, at=None):
        """One line per change. A short unknown moment between two screens has no line: the time of the next one covers it."""
        at = at or time.time()
        name = screen or ('battle (no known mark)' if fighting else 'unknown')
        if name == 'unknown':
            self._unknown_since = self._unknown_since or at
            if time.time() - self._unknown_since < LOG_UNKNOWN:
                return
            at = self._unknown_since
        else:
            self._unknown_since = None
        if name == self._seen:
            return
        if self._tapped:
            self.trace(f'screen {name} {(at - self._tap_at) * 1000:.0f} ms after {self._tapped}')
        else:
            self.trace(f'screen {name} after {(at - self._seen_at) * 1000:.0f} ms')
        self._seen, self._seen_at, self._tapped = name, at, None

    def _look(self, img):
        screen = self.vision.screen(img)
        self._note_screen(screen)
        return screen

    def _answered(self, how):
        """For an answer that is no new screen: without it a later screen would count as the answer to this tap."""
        what, self._tapped = self._tapped, None
        if what:
            ms = (time.time() - self._tap_at) * 1000
            self.trace(lambda: f'{how() if callable(how) else how} {ms:.0f} ms after {what}')

    def _no_answer(self, what, nth=0):
        if self._held[0] == what:
            return
        secs = time.time() - self._tap_at
        self.trace(lambda: f'no answer to {what} in {secs:.1f} s{f", try {nth}/{TAPS}" if nth else ""}, {self._diag_buf.still()}')

    def _held_back(self, what, why):
        """The main loop may refuse the same tap many times a second: only the first one has a line."""
        now = time.time()
        if what != self._held[0] or now - self._held[1] >= LOG_WAIT:
            self.trace(lambda: f'tap {what} held back: {why() if callable(why) else why}')
        self._held = what, now

    def _waited(self, since, what):
        secs = time.time() - since
        if secs >= LOG_WAIT:
            self.trace(f'waited {secs:.1f} s for {what}')

    def _window_text(self):
        looks = ((name, getattr(self.win, name, None)) for name in ('minimized', 'offscreen', 'content_width'))
        return ' '.join(f'{name}={look()}' for name, look in looks if look)

    def _capture(self):
        self._picture_at = time.time()
        img = self.win.capture()
        if img is None and self._no_picture_since is None:
            self._no_picture_since = self._picture_at
            self.trace(lambda: f'no picture: {self._window_text()}')
        elif img is not None and self._no_picture_since is not None:
            self.trace(f'picture back after {time.time() - self._no_picture_since:.1f} s')
            self._no_picture_since = None
        return img

    def _auto_text(self):
        score, white = self.vision.auto_seen
        return f'score={score:.2f} limit={BATTLE_AUTO_THRESHOLD} white={white:.2f} limit={BATTLE_AUTO_WHITE}'

    def stop(self):
        self._stop.set()

    @property
    def stopping(self):
        return self._stop.is_set()

    def request_pause(self):
        """Pauses at the next safe point: between battles, just before a tap, never mid-battle."""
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
            self._waited(self.pause_start, 'Resume')
            self.paused_secs += time.time() - self.pause_start
            self.paused, self.pause_start = False, None
            self.on_update(self)
        self.log(t('log_resumed'))
        return True

    def _remember(self, img):
        self._diag_buf.remember(img)

    def dump_recent(self):
        return self._diag_buf.dump(os.path.join(DIAG, f'run_{self.run_id}'), DIAG, DIAG_KEEP_RUNS)

    def dump_stopped(self):
        """A player often presses Stop because something looks wrong. A folder of another kind, so that these never
        push out the pictures of failed runs."""
        self._diag_buf.dump(os.path.join(DIAG, f'stopped_{self.run_id}'), DIAG, DIAG_KEEP_RUNS, STOPPED_FRAMES)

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
            raw_part = f' raw={raw.shape[1]}x{raw.shape[0]}' if raw is not None else ''
            self.trace(lambda: f'[diag] {tag} frame={img.shape[1]}x{img.shape[0]}{raw_part} {self.vision.diagnose(img)}')
        return path

    def wait_restored(self):
        """Minimised game: wait with no limit (F8 / Stop still work). The wait counts as a pause: not in the run time,
        minute limit or per-battle limit."""
        self.waiting, self.waiting_reason, self.pause_start = True, 'minimized', time.time()
        self.log(t('log_wait_minimized'), 'warn')
        self.on_update(self)
        try:
            while self.win.alive() and self.win.minimized():
                self.check_stop()
                time.sleep(0.2)
        finally:
            self._waited(self.pause_start, 'the game window to be restored')
            waited = time.time() - self.pause_start
            self.paused_secs += waited
            self._shift += waited
            self.waiting, self.waiting_reason, self.pause_start = False, '', None
            self.on_update(self)
        self.log(t('log_restored'))
        self._stop.wait(1.0)

    def wait_story_team(self):
        """Never tap Start Quest for the user (the team could be wrong): alert and wait for them.
        The wait does not count as run time."""
        self.waiting, self.waiting_reason, self.pause_start = True, 'story_team', time.time()
        self.log(t('log_story_team_wait'), 'warn')
        self.on_update(self)
        left_since = now = None
        try:
            while True:
                self.check_stop()
                if not self.win.alive():
                    raise BotError(t('err_game_closed'), 'err_game_closed')
                if not self.win.minimized():
                    im = self._capture()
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
            self._waited(self.pause_start, f'the player to start the Story Team battle, last screen {now or "unknown"}')
            waited = time.time() - self.pause_start
            self.paused_secs += waited
            self._shift += waited
            self.waiting, self.waiting_reason, self.pause_start = False, '', None
            self.on_update(self)
        self.log(t('log_story_team_resumed'))
        return self.vision.screen(self.grab())

    def _story_team_ready(self, img):
        """Full means no yellow slot and Start Quest lit on 2 frames 0.25 s apart. An empty slot fails at once; an unlit
        Start Quest is only believed from the 3rd frame (a new screen is still fading in)."""
        looks, was_full = 1, False
        while True:
            if self.vision.story_team_has_empty(img):
                self.trace(lambda: f'Story Team has an empty slot: yellow={self.vision.story_team_yellow(img)} px '
                                   f'limit={STORY_TEAM_YELLOW_PX}')
                return False
            full = self.vision.ready_state(img) == 'ready'
            if full and was_full:
                return True
            if not full and looks >= STORY_TEAM_NOT_FULL_LOOKS:
                self.trace(f'Story Team: Start Quest not lit on look {looks}')
                return False
            self._stop.wait(LOOK_AGAIN)
            img = self.grab()
            if self.vision.screen(img) != 'story_team':
                return False
            looks, was_full = looks + 1, full

    def grab(self, timeout=15.0):
        deadline = time.time() + timeout
        while True:
            self.check_stop()
            if not self.win.alive():
                raise BotError(t('err_game_closed'), 'err_game_closed')
            if self.win.minimized():
                if self.cfg.auto_restore:
                    if self.adb:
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
            t0 = time.perf_counter()
            img = self._capture()
            dt_ms = (time.perf_counter() - t0) * 1000.0
            if dt_ms > 500.0:
                now = time.monotonic()
                if now - self._slow_logged_at >= 5.0:
                    self._slow_logged_at = now
                    self.trace(f'[slow] capture={dt_ms:.0f}ms')
            if img is not None:
                if self.win.content_width() < MIN_CONTENT_W:
                    self.trace(lambda: f'game too small: {self._window_text()} limit={MIN_CONTENT_W}')
                    raise BotError(t('err_small', min=MIN_CONTENT_W), 'err_small')
                self._remember(img)
                self._last_img = img
                return img
            if time.time() > deadline:
                self._waited(self._no_picture_since, 'a picture')
                raise BotError(t('err_no_capture'), 'err_no_capture')
            time.sleep(0.3)

    def wait_pointer(self):
        if self.adb:
            return
        since = time.time()
        pos = self.win.cursor_on_game()
        if pos != self._cursor:
            self._cursor, self._cursor_moved = pos, time.time()
        while self._cursor is not None and time.time() - self._cursor_moved < POINTER_STILL:
            self.check_stop()
            if time.time() - since > POINTER_TIMEOUT:
                self._waited(since, 'the pointer to rest')
                raise BotError(t('err_pointer'), 'err_pointer')
            time.sleep(0.03)
            pos = self.win.cursor_on_game()
            if pos != self._cursor:
                self._cursor, self._cursor_moved = pos, time.time()
        self._waited(since, 'the pointer to rest')

    def tap_battle_auto(self, point):
        self.wait_pointer()
        pointer_moved = self._cursor_moved
        if not self.battle_auto_stays_off():
            self._held_back('AUTO', lambda: f'it did not stay off, {self._auto_text()}')
            return False
        self.pause(0)
        tapped = self.click(
            point, lambda im: self._cursor_moved == pointer_moved and self.vision.battle_auto_off_point(im) is not None,
            'AUTO', spread=BATTLE_AUTO_SPREAD,
            why=lambda: 'the pointer moved' if self._cursor_moved != pointer_moved else f'no longer off, {self._auto_text()}')
        self._tapped = None
        return tapped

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

    def click(self, point, check, what, spread=TAP_OFFSET, nth=0, why='the screen had changed', on_send=None):
        """`point` may be a function of the frame. Taps only if `check` passes on a frame captured right before,
        else returns False. Stop pressed at any time before the button goes down also prevents the tap. `on_send()` runs
        only when the tap is about to be sent. For the log: `what` is the English name of the button, `nth` the number of
        the try (0: no limit on tries), `why` the reason when `check` fails (text or function)."""
        self.wait_pointer()
        img = self._last_check = self.grab()
        if not check(img):
            self._held_back(what, why)
            return False
        bx, by = point(img) if callable(point) else point
        if self.cfg.tap_offset:
            bx, by = tap_random.jitter(bx, by, spread)

        def before_down():
            self.check_stop()
            if on_send:
                on_send()
        sent_at = time.time()
        self._tap_img = img
        hold = tap_random.hold_s(self.cfg.tap_delay, shop=False)
        if hold is not None:
            self.win.click(bx, by, hold=hold, before_down=before_down)
        else:
            self.win.click(bx, by, before_down=before_down)
        self._tapped, self._tap_at, self._held = what, sent_at, ('', 0.0)
        self.trace(lambda: f'tap {what} ({bx:.0f}, {by:.0f}){f" try {nth}/{TAPS}" if nth else ""} '
                           f'picture={(sent_at - self._picture_at) * 1000:.0f} ms: sent')
        return True

    def pause(self, base):
        wait = tap_random.delay_s(self.cfg.tap_delay, shop=False, base=base)
        if wait > 0:
            self._stop.wait(wait)

    def nap(self, interval):
        """An ADB capture (screencap 0.15-0.45 s) already counts toward the wait, so only the rest of `interval` is
        slept; the Steam window sleeps the full `interval`."""
        if self.adb:
            interval -= getattr(self.win, 'last_capture_ms', 0.0) / 1000.0
            if interval <= 0:
                return
        time.sleep(interval)

    def wait_for(self, cond, timeout, interval=0.1):
        deadline = self._game_time() + timeout
        while True:
            img = self.grab()
            if cond(img):
                return img
            if self._game_time() > deadline:
                return None
            self.nap(interval)

    def leif_limit_reached(self):
        return self.cfg.max_leif > 0 and self.leif_used >= self.cfg.max_leif

    def leif_text(self):
        return f'{self.leif_used}/{self.cfg.max_leif}' if self.cfg.max_leif > 0 else str(self.leif_used)

    @staticmethod
    def _pt(point, anchor, img):
        return shift_pt(point, layout(img)[{'L': 0, 'C': 1, 'R': 2}[anchor]])

    def _popup_click_refused(self, state, what):
        if state != 'energy_popup':
            return PopupLeft()
        return BotError(t('err_screen_changed', what=what) + t('image', path=self.save_debug(self._last_check, 'screen_changed')),
                        'err_screen_changed')

    def _recover_if_frozen(self, what, recovered):
        frozen, _ = is_picture_frozen(self.win, self._tap_img, self._last_img)
        if not frozen:
            return 'not_frozen', None
        if recovered:
            raise BotError(t('err_picture_frozen', secs=f'{FROZEN_WAIT:.0f}')
                           + t('image', path=self.save_debug(self._last_img, 'picture_frozen')), 'err_picture_frozen')
        resumed, img, _ = recover_frozen_capture(
            self.win, self._tap_img, self.cfg.auto_restore, self.grab, self._stop.wait, self._game_time,
            self.trace, self.log, t('log_auto_woke'), what=what, check_stop=self.check_stop)
        if not resumed:
            raise BotError(t('err_picture_frozen', secs=f'{FROZEN_WAIT:.0f}')
                           + t('image', path=self.save_debug(img, 'picture_frozen')), 'err_picture_frozen')
        return 'resumed', img

    def click_in_popup(self, point, check, what, done, shown=None):
        """`what` is the English name for the log, `shown` the name in the message for the player."""
        recovered = False
        for tap in range(TAPS):
            self.pause(0)
            if not self.click(point, check, what, nth=tap + 1):
                if done(self._last_check):
                    return True
                state = self.vision.energy_popup_state(self._last_check)
                if not tap or state != 'covered':
                    raise self._popup_click_refused(state, shown or what)
            if self.wait_for(done, ANSWER_WAIT) is not None:
                self._answered('answer')
                return True
            self._no_answer(what, tap + 1)
            state, img = self._recover_if_frozen(what, recovered)
            if state == 'resumed':
                recovered = True
                if done(img):
                    self._answered('answer')
                    return True
        return False

    def reconnect(self, img):
        if self._reconnected_at is None or time.time() - self._reconnected_at >= CONNECTION_TAP_EVERY:
            if self._tapped == 'Reconnect':
                self._no_answer('Reconnect')
                self._tapped = None
            self.pause(0)
            if not self.click(self._pt(CONNECTION_TAP, 'C', img), self.vision.is_connection_error, 'Reconnect'):
                return False
            self._reconnected_at = time.time()
        return True

    def _connection_lost(self, img, since):
        return BotError(t('err_connection', secs=f'{time.time() - since:.0f}')
                        + t('image', path=self.save_debug(img, 'connection')), 'err_connection')

    def wait_for_purchase(self, is_offered):
        tapped = offered_since = self._game_time()
        covered_since = None
        while True:
            img = self.grab()
            s = self._look(img)
            if s in BETWEEN_BATTLES:
                return BuyAnswer.PROVEN
            now = self._game_time()
            offered = s == 'energy_popup' and is_offered(img)
            covered = not offered and s in ('energy_popup', 'covered')
            offered_since = (offered_since or now) if offered else None
            covered_since = (covered_since or now) if covered else None
            if offered and now - offered_since >= ANSWER_WAIT:
                return BuyAnswer.STILL_OFFERED
            if covered and now - covered_since >= COVERED_LIMIT or now - tapped >= UNKNOWN_LIMIT:
                self.trace(lambda: f'waited {now - tapped:.1f} s for the stage after Buy: last screen {s or "unknown"}, popup covered '
                                   f'or changed for {now - covered_since if covered else 0:.1f} s, {self._diag_buf.still()}')
                return BuyAnswer.NOT_PROVEN
            if s == 'connection':
                self.reconnect(img)
            self.nap(LOOP_SLEEP)

    def buy_until_proven(self, point, is_offered):
        def purchase_open():
            self._purchase_unproven = True

        recovered = False
        for tap in range(TAPS):
            self.pause(0)
            if not self.click(point, is_offered, 'Buy', nth=tap + 1, on_send=purchase_open) and not tap:
                raise self._popup_click_refused(self.vision.energy_popup_state(self._last_check), 'Buy')
            answer = self.wait_for_purchase(is_offered)
            if answer is BuyAnswer.STILL_OFFERED:
                self._no_answer('Buy', tap + 1)
                state, img = self._recover_if_frozen('Buy', recovered)
                if state == 'resumed':
                    recovered = True
                    if self._look(img) in BETWEEN_BATTLES:
                        answer = BuyAnswer.PROVEN
                        break
                    if not is_offered(img):
                        answer = self.wait_for_purchase(is_offered)
                        break
            if answer is not BuyAnswer.STILL_OFFERED or self.time_up():
                break
        self._purchase_unproven = answer is not BuyAnswer.PROVEN
        return not self._purchase_unproven

    def handle_energy_popup(self, img):
        v = self.vision
        owned = None
        cancel_pt = self._pt(PE_CANCEL, 'C', img)
        leif_pt = self._pt(PE_LEIF_OPTION, 'C', img)
        buy_pt = self._pt(PE_BUY, 'C', img)
        is_popup = lambda im: v.energy_popup_state(im) == 'energy_popup'
        is_right = lambda im: is_popup(im) and v.energy_popup(im).layout_ok
        is_selected = lambda im: is_popup(im) and v.energy_popup(im).leif_selected
        cancel = lambda: self.click_in_popup(cancel_pt, is_popup, 'Cancel', lambda im: v.energy_popup_state(im) is None)

        def is_offered(im):
            nonlocal owned
            if not is_selected(im):
                return False
            now = v.owned_leif(im)
            owned = now if owned is None else owned
            return v.same_number(now, owned)

        allowed = self.cfg.buy_energy_with_leif and not self.leif_limit_reached()
        if not allowed:
            cancel()
            if self.cfg.buy_energy_with_leif:
                raise Finished(t('done_no_energy_limit', used=self.leif_text()), 'done_no_energy_limit')
            raise Finished(t('done_no_energy_off'), 'done_no_energy_off')
        info = v.energy_popup(img)
        self.trace(lambda: f'energy popup: {info} leif_selected={info.leif_selected}')
        if not info.layout_ok:
            cancel()
            raise BotError(t('err_popup_layout') + t('image', path=self.save_debug(img, 'energy_popup_layout')),
                           'err_popup_layout')
        if not info.leif_selected and not self.click_in_popup(leif_pt, is_right, 'Leif option', is_selected, t('what_leif')):
            cancel()
            self.trace(lambda: f'[diag] leif_select before Cancel: {v.energy_popup(self._last_check)}')
            raise BotError(t('err_leif_select'), 'err_leif_select')
        self.pause(SETTLE_DEFAULT)
        if not self.buy_until_proven(buy_pt, is_offered):
            after = self.grab()
            self.trace(lambda: f'Buy not proven: {v.energy_popup(after)} leif_number_changed='
                               f'{v.changed_px(v.owned_leif(after), owned)} px limit={OWNED_CHANGED_PX}')
            raise BotError(t('err_after_buy') + t('image', path=self.save_debug(after, 'after_buy')), 'err_after_buy')
        self.leif_used += 1
        self.trace(f'Leif used {self.leif_used - 1} -> {self.leif_used} max={self.cfg.max_leif or "no limit"} proof: screen {self._seen}')
        self.log(t('log_bought', energy=ENERGY_PER_LEIF, used=self.leif_text()), 'win')
        self.on_update(self)
        return True

    def left_state(self, state):
        """An unknown screen counts only if `state` stays gone for GONE_HOLD s or is still gone at ANSWER_WAIT: the tap
        glow hides the button briefly, which looks like a change, and Start gets tapped twice."""
        hold = GONE_HOLD_STATE.get(state, GONE_HOLD)
        if self.adb:
            self._stop.wait(0.08)
        deadline = self._game_time() + ANSWER_WAIT
        since = None
        while self._game_time() < deadline:
            im = self.grab()
            if self.vision.is_screen(im, state):
                since = None
                time.sleep(0.05 if self.adb else 0.03)
                continue
            now = self.vision.screen(im)
            if now == state:
                since = None
            elif now is not None:
                self._note_screen(now)
                return True
            else:
                since = since or time.time()
                if time.time() - since >= hold:
                    self._note_screen(None, state in ('ready', 'story_team'), since)
                    return True
            time.sleep(0.05 if self.adb else 0.03)
        return since is not None

    def act(self, point, state, what, spread=TAP_OFFSET, settle=None, check=None):
        """Taps until `state` is gone, at most TAPS times, then stops the run. `settle`: seconds before the first tap
        (default SETTLE / SETTLE_DEFAULT). `check(frame)` gates the tap (default: frame shows `state`).
        Returns False if no tap was sent."""
        is_state = check or (lambda im: self.vision.is_screen(im, state))
        self.pause(SETTLE.get(state, SETTLE_DEFAULT) if settle is None else settle)
        recovered = False
        for tap in range(1, TAPS + 1):
            if tap > 1:
                self.pause(0)
            if not self.click(point, is_state, what, spread=spread, nth=tap):
                return tap > 1
            if self.left_state(state):
                return True
            self._no_answer(what, tap)
            res, img = self._recover_if_frozen(what, recovered)
            if res == 'resumed':
                recovered = True
                if not self.vision.is_screen(img, state):
                    return True
        raise BotError(t('err_stuck', what=what, n=TAPS)
                       + t('image', path=self.save_debug(self.grab(), 'stuck')), 'err_stuck')

    def pass_clear(self, img):
        is_clear = lambda im: self._look(im) == 'clear'
        clear_pt = self._pt(CLEAR_TAP, 'C', img)
        if self.wait_for(lambda im: not is_clear(im), CLEAR_FIRST) is not None:
            return
        recovered = False
        for tap in range(1, TAPS + 1):
            self.pause(0)
            self.click(clear_pt, is_clear, 'CLEAR', nth=tap)
            if self.wait_for(lambda im: not is_clear(im), ANSWER_WAIT) is not None:
                return
            self._no_answer('CLEAR', tap)
            res, img = self._recover_if_frozen('CLEAR', recovered)
            if res == 'resumed':
                recovered = True
                if not is_clear(img):
                    return
        raise BotError(t('err_clear_stuck') + t('image', path=self.save_debug(self.grab(), 'clear_stuck')), 'err_clear_stuck')

    def popup_point(self, img):
        return self.vision.tap_close_point(img) if self._look(img) == 'tap_close' else None

    def close_popup(self):
        """A "Tap to close." line at another place belongs to the next popup."""
        tapped = None

        def place(img):
            nonlocal tapped
            tapped = self.popup_point(img)
            return tapped

        def is_closed(img):
            point = self.popup_point(img)
            return point is None or max(abs(a - b) for a, b in zip(point, tapped)) > POPUP_MOVED

        recovered = False
        for tap in range(1, TAPS + 1):
            self.pause(SETTLE_DEFAULT)
            if not self.click(lambda _img: tapped, place, 'Tap to close', nth=tap):
                return
            if self.wait_for(is_closed, ANSWER_WAIT) is not None:
                self.step(t('log_popup_closed'))
                return
            self._no_answer('Tap to close', tap)
            res, img = self._recover_if_frozen('Tap to close', recovered)
            if res == 'resumed':
                recovered = True
                if is_closed(img):
                    self.step(t('log_popup_closed'))
                    return
        raise BotError(t('err_popup_stuck') + t('image', path=self.save_debug(self.grab(), 'popup_stuck')), 'err_popup_stuck')

    def enter_stage(self, img):
        """Taps Ready once the title matches on two frames in a row (after STAGE_TITLE_DOUBTS mismatches, taps anyway).
        Returns the title on the frame allowed to tap; if the screen leaves first, the title on the first frame
        (later frames may be fading out)."""
        first_title = title = stage_title_gray(img)
        doubts = STAGE_TITLE_DOUBTS

        def title_settled(im):
            nonlocal title, doubts
            while self.vision.is_screen(im, 'stage'):
                if doubts:
                    before, title = title, stage_title_gray(im)
                    doubts = doubts - 1 if stage_changed(title, before) else 0
                if not doubts:
                    return True
                self._stop.wait(LOOK_AGAIN)
                self.wait_pointer()
                im = self.grab()
            return False

        self.act(self._pt(STAGE_READY, 'R', img), 'stage', 'Ready', check=title_settled)
        return first_title if doubts else title

    def done(self):
        return self.cfg.runs > 0 and self.runs_done >= self.cfg.runs

    def total_text(self):
        return str(self.cfg.runs) if self.cfg.runs > 0 else '∞'

    def time_up(self):
        """Pauses excluded; checked only between battles, so a running battle always finishes."""
        return self.cfg.max_minutes > 0 and self.elapsed() >= self.cfg.max_minutes * 60

    def _end_if_done(self):
        story = self.cfg.mode == 'story'
        if self.done():
            key = 'done_story_runs' if story else 'done_runs'
            raise Finished(t(key, runs=self.runs_done), key)
        if self.time_up():
            key = 'done_story_time' if story else 'done_time'
            raise Finished(t(key, mins=f'{self.cfg.max_minutes:g}', runs=self.runs_done), key)

    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _loop(self):
        v = self.vision
        img = self.grab()
        first = self._look(img)
        if first == 'inventory_full':
            raise BotError(t('err_inventory_full') + t('image', path=self.save_debug(img, 'inventory_full')), 'err_inventory_full')
        if first not in ('ready', 'story_team', 'try_again', 'supporter', 'stage', 'quick', 'energy_popup', 'tap_close', 'friend',
                         'connection_unlocked', 'result', 'clear_portal_popup', 'clear_portal', 'friendly_dir'):
            raise BotError(t('err_not_ready') + t('image', path=self.save_debug(img, 'not_ready')), 'err_not_ready')
        story_mode = self.cfg.mode == 'story'
        need_next = False
        entered_stage = None
        stage_entered = False
        story_skipped = False
        buy = t('buy_on', max=self.cfg.max_leif or '∞') if self.cfg.buy_energy_with_leif else t('buy_off')
        self.log(t('log_begin_story' if story_mode else 'log_begin', runs=self.total_text(), buy=buy))
        if self.cfg.max_minutes > 0:
            self.log(t('log_time_limit', mins=f'{self.cfg.max_minutes:g}'))
        in_battle, battle_started, clear_seen = False, 0.0, False
        battle_auto_at, battle_auto_streak, battle_auto_off = 0.0, 0, None
        ref, raw_ref, still_since, covered_since = None, None, time.time(), None
        known_at = time.time()
        conn_lost, conn_since, conn_seen_at, message_since = False, None, None, None
        while True:
            img = self.grab()
            shift, self._shift = self._shift, 0.0
            if shift:
                still_since, known_at, battle_started = still_since + shift, known_at + shift, battle_started + shift
                covered_since = covered_since and covered_since + shift
                message_since = message_since and message_since + shift
                if conn_lost:
                    conn_since, conn_seen_at = conn_since + shift, conn_seen_at + shift
                ref = None
            s = v.screen(img)
            self._note_screen(s, in_battle and not clear_seen)
            if s is not None:
                known_at = time.time()
            if s == 'covered':
                covered_since = covered_since or time.time()
            else:
                if conn_since and covered_since:
                    conn_seen_at += time.time() - covered_since
                covered_since = None
            message_since = (message_since or time.time()) if s == 'connection' else None
            if conn_lost and s not in (None, 'covered', 'connection'):
                conn_lost = False
                self._waited(conn_since, 'the connection')
                self.log(t('log_reconnected'))
            if s is not None:
                ref, still_since = None, time.time()
            if s == 'connection':
                seen_at = time.time()
                if conn_since and not conn_lost and seen_at - conn_seen_at >= COVERED_LIMIT:
                    conn_since = None
                first_seen = conn_since or message_since
                if seen_at - first_seen >= CONNECTION_WAIT:
                    raise self._connection_lost(img, first_seen)
                if self.reconnect(img):
                    conn_since, conn_seen_at = first_seen, seen_at
                    if not conn_lost:
                        conn_lost = True
                        self.log(t('log_connection_lost'), 'warn')
            elif s == 'energy_popup':
                try:
                    self.handle_energy_popup(img)
                except PopupLeft:
                    pass
            elif s == 'inventory_full':
                raise BotError(t('err_inventory_full') + t('image', path=self.save_debug(img, 'inventory_full')), 'err_inventory_full')
            elif s == 'connection_unlocked':
                if self.act(self._pt(CONN_UNLOCK_OK, 'C', img), 'connection_unlocked', 'OK'):
                    self.log(t('log_connection_unlocked'))
            elif s == 'story_team':
                if self._story_team_ready(img):
                    self._end_if_done()
                    if self.pause_point():
                        ref, still_since, known_at = None, time.time(), time.time()
                        continue
                    self.step(t('log_story_team_full'))
                    started = self.act(self._pt(START_BTN, 'R', img), 'story_team', 'Start')
                    in_battle, battle_started, clear_seen = True, time.time() - self._shift, False
                    self._battle_reported = False
                    if started:
                        self.step(t('log_started', n=self.runs_done + 1, total=self.total_text()))
                else:
                    now = self.wait_story_team()
                    if now in (None, 'covered', 'connection', 'skip', 'story_skip', 'clear', 'result'):
                        in_battle, battle_started, clear_seen = True, time.time() - self._shift, (now in ('clear', 'result'))
                        self._battle_reported = False
                ref, still_since, known_at = None, time.time(), time.time()
            elif s == 'tap_close':
                self.close_popup()
            elif s == 'rank_up':
                if self.act(self._pt(RANK_UP_TAP, 'C', img), 'rank_up', 'Rank Up', spread=RANK_UP_SPREAD):
                    self.step(t('log_rank_up'))
            elif s == 'skip_tutorial':
                if self.act(v.skip_tutorial_point(img), 'skip_tutorial', 'Skip Tutorial', spread=STORY_SPREAD):
                    self.step(t('log_skip_tutorial'))
            elif s == 'quick_menu':
                if self.act(v.quick_menu_close_point(img), 'quick_menu', 'Quick Menu', spread=QUICK_MENU_SPREAD):
                    self.step(t('log_quick_menu_close'))
            elif s == 'skip':
                if self.act(v.skip_point(img), 'skip', 'Skip', spread=STORY_SPREAD):
                    self.step(t('log_skip_button'))
            elif s == 'story_skip':
                self.act(self._pt(SKIP_CONFIRM, 'C', img), 'story_skip', 'Confirm')
                if story_mode and stage_entered and not in_battle:
                    story_skipped = True
            elif s == 'friend':
                if self.act(self._pt(FRIEND_CANCEL, 'C', img), 'friend', 'Cancel'):
                    self.step(t('log_friend_cancel'))
            elif s == 'clear_portal_popup':
                if self.act(self._pt(STOP_EXPLORING_BTN, 'C', img), 'clear_portal_popup', 'Stop Exploring'):
                    self.step(t('log_stop_exploring'))
            elif s == 'clear_portal':
                if self.act(self._pt(CLEAR_PORTAL_TAP, 'C', img), 'clear_portal', 'Clear Portal', spread=FRIENDLY_DIR_SPREAD):
                    self.step(t('log_clear_portal'))
            elif s == 'friendly_dir':
                hit = v.friendly_dir(img)
                if hit:
                    d, pt, _ = hit
                    if self.act(pt, 'friendly_dir', f'Direction {d}', spread=FRIENDLY_DIR_SPREAD):
                        self.step(t('log_friendly_dir', dir=d))
            elif s in ('ready', 'try_again', 'supporter', 'stage', 'quick'):
                if s == 'try_again' and in_battle and not clear_seen:
                    raise BotError(t('err_defeat', n=self.runs_done + 1, total=self.total_text())
                                   + t('image', path=self.save_debug(img, 'defeat')), 'err_defeat')
                if story_mode and s == 'stage' and not need_next and stage_entered and story_skipped:
                    need_next, stage_entered, story_skipped = True, False, False
                self._end_if_done()
                if self.pause_point():
                    ref, still_since, known_at = None, time.time(), time.time()
                    continue
                if s == 'ready':
                    started = self.act(self._pt(START_BTN, 'R', img), 'ready', 'Start')
                    in_battle, battle_started, clear_seen = True, time.time() - self._shift, False
                    self._battle_reported = False
                    if started:
                        self.step(t('log_started', n=self.runs_done + 1, total=self.total_text()))
                elif s == 'try_again':
                    if story_mode:
                        self.act(self._pt(LEAVE_BTN, 'L', img), 'try_again', 'Leave')
                    else:
                        self.act(self._pt(TRY_AGAIN, 'R', img), 'try_again', 'Try again')
                elif s == 'stage':
                    if story_mode and need_next:
                        self._stop.wait(LOOK_AGAIN)
                        img = self.grab()
                        if not v.is_screen(img, 'stage'):
                            continue
                        if entered_stage is not None:
                            title = stage_title_gray(img)
                            diff, px = stage_diff(title, entered_stage), stage_changed_px(title, entered_stage)
                            changed = stage_changed(title, entered_stage)
                            waited = LOOK_AGAIN
                            while not changed and waited < STAGE_NEXT_WAIT - 1e-6:
                                self._stop.wait(LOOK_AGAIN)
                                waited += LOOK_AGAIN
                                img = self.grab()
                                if not v.is_screen(img, 'stage'):
                                    break
                                title = stage_title_gray(img)
                                diff, px = stage_diff(title, entered_stage), stage_changed_px(title, entered_stage)
                                changed = stage_changed(title, entered_stage)
                            if not v.is_screen(img, 'stage'):
                                continue
                            cleared_s = v.stage_cleared_score(img)
                            cleared = cleared_s >= SCREEN_THRESHOLD
                            below_s = stage_below_score(img)
                            below = below_s >= STAGE_BELOW_THRESHOLD
                            chapter_end = (not changed) and cleared and (not below)
                            self.trace(lambda: (
                                f'story stage: changed={"yes" if changed else "no"} '
                                f'diff={diff:.1f}/{STAGE_CHANGED_DIFF} px={px}/{STAGE_CHANGED_PX} '
                                f'cleared={"yes" if cleared else "no"}({cleared_s:.2f}) '
                                f'below={"yes" if below else "no"}({below_s:.1f}) '
                                f'chapter_end={"yes" if chapter_end else "no"}'
                            ))
                            need_next = False
                            if changed:
                                self.step(t('log_next_stage'))
                        else:
                            need_next = False
                            self.step(t('log_next_stage'))
                    if story_mode:
                        entered_stage = self.enter_stage(img)
                    else:
                        self.act(self._pt(STAGE_READY, 'R', img), 'stage', 'Ready')
                    stage_entered, story_skipped = True, False
                elif s == 'quick':
                    if self.act(self._pt(QUICK_TOGGLE, 'R', img), 'quick', 'Quick Battling', spread=QUICK_SPREAD):
                        self.log(t('log_quick_off'))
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
                               secs=f'{time.time() - battle_started:.0f}'))
                    self.on_update(self)
                to_stage = story_mode or self.done()
                self.act(self._pt(RESULT_CONFIRM, 'R', img), 'result', 'Confirm',
                         settle=SETTLE_RESULT_TO_STAGE if to_stage else None)
            elif conn_lost and not (in_battle and s is None):
                if time.time() - conn_since >= CONNECTION_WAIT:
                    raise self._connection_lost(img, conn_since)
            elif s == 'covered':
                if time.time() - covered_since > COVERED_LIMIT:
                    raise BotError(t('err_unknown_popup', secs=f'{COVERED_LIMIT:.0f}')
                                   + t('image', path=self.save_debug(img, 'unknown_popup')), 'err_unknown_popup')
            else:
                small = small_gray(img)
                moved = ref is not None and np.abs(small - ref).mean() > STILL_DIFF
                if ref is None or moved:
                    ref, raw_ref, still_since = small, img, time.time()
                if time.time() - still_since >= IDLE_FROZEN_CHECK and time.time() - self._battle_wake_at >= WAKE_COOLDOWN:
                    frozen, reason = is_picture_frozen(self.win, raw_ref, img)
                    if frozen:
                        woke = wake_frozen_window(self.win, self.cfg.auto_restore, reason, self.log, t('log_auto_woke'))
                        if woke or reason is None:
                            self._battle_wake_at = time.time()
                if conn_lost:
                    if time.time() - still_since > STATIC_LIMIT:
                        raise self._connection_lost(img, conn_since)
                    if moved and time.time() - conn_seen_at >= COVERED_LIMIT:
                        conn_lost = False
                        self._waited(conn_since, 'the connection')
                        self.log(t('log_reconnected'))
                if time.time() - still_since > STATIC_LIMIT:
                    raise BotError(t('err_static', secs=f'{STATIC_LIMIT:.0f}')
                                   + t('image', path=self.save_debug(img, 'unknown_screen')), 'err_static')
                if not in_battle and time.time() - known_at > UNKNOWN_LIMIT:
                    raise BotError(t('err_unknown_screen', secs=f'{UNKNOWN_LIMIT:.0f}')
                                   + t('image', path=self.save_debug(img, 'unknown_screen')), 'err_unknown_screen')
                auto_wait = BATTLE_AUTO_AGAIN if battle_auto_streak else BATTLE_AUTO_EVERY
                if in_battle and not conn_lost and self.cfg.auto_always_on and time.time() - battle_auto_at >= auto_wait:
                    battle_auto_at = time.time()
                    pt = v.battle_auto_off_point(img)
                    if (pt is not None) is not battle_auto_off:
                        battle_auto_off = pt is not None
                        self.trace(lambda: f'AUTO off={battle_auto_off}: {self._auto_text()}')
                    if pt is not None:
                        battle_auto_streak += 1
                        if battle_auto_streak >= 2:
                            if self.tap_battle_auto(pt):
                                self.log(t('log_battle_auto_on'))
                                battle_auto_off = None
                            battle_auto_streak = 0
                    else:
                        battle_auto_streak = 0
                if in_battle and time.time() - battle_started - self._shift > self.cfg.battle_timeout_min * 60:
                    raise BotError(t('err_battle_timeout', mins=f'{self.cfg.battle_timeout_min:g}')
                                   + t('image', path=self.save_debug(img, 'battle_timeout')), 'err_battle_timeout')
            if s is not None:
                battle_auto_streak, battle_auto_off = 0, None
            if in_battle and not conn_lost and s in (None, 'clear', 'result') and not self._battle_reported:
                self._battle_reported = True
                if self._on_activity:
                    try:
                        self._on_activity('emulator' if self.adb else 'steam')
                    except Exception:
                        pass
            if s is None or s in ('covered', 'connection'):
                self._stop.wait(BATTLE_SLEEP if in_battle and s is None else LOOP_SLEEP)

    def _run(self):
        keep_awake(True)
        self.started = datetime.now()
        self._seen_at = time.time()
        failed, code = False, ''
        try:
            prepare_emulator(self.win, self.cfg.auto_restore, self.log, t, restore_emulator, 'log_auto_restored',
                             trace_fn=self.trace)
            try:
                self._loop()
            finally:
                if self._purchase_unproven:
                    self.log(t('log_purchase_unproven'), 'warn')
        except Finished as e:
            self.outcome, self.result, code = 'done', str(e), e.code
            self.log(self.result, 'done')
        except StopRequested:
            self.outcome, self.result, code = 'stopped', t('stopped'), 'stopped'
            self.log(self.result, 'warn')
        except BotError as e:
            self.outcome, self.result, code = 'failed', str(e), e.code
            self.log(self.result, 'error')
            self.trace_stop(e)
            failed = True
        except Exception as e:
            self.outcome, self.result, code = 'failed', t('err_unexpected', err=repr(e)), type(e).__name__
            self.log(self.result, 'error')
            self.trace_crash(e)
            self._on_crash(e)
            failed = True
        finally:
            if failed:
                self.trace(lambda: f'last screen {self._seen if self._unknown_since is None else "unknown"} for '
                                   f'{time.time() - (self._unknown_since or self._seen_at):.1f} s, {self._diag_buf.still()}')
                folder = self.dump_recent()
                if folder:
                    self.log(t('log_diag_saved', n=len(self._recent), folder=folder))
            elif self.outcome == 'stopped':
                self.dump_stopped()
            self.trace_end(self.outcome or 'failed', code, self.elapsed(), battles=self.runs_done, leif=self.leif_used)
            keep_awake(False)
            self.write_history()
            self.on_update(self)

    def write_history(self):
        row = {'started': f'{self.started:%Y-%m-%d %H:%M:%S}',
               'minutes': f'{self.elapsed() / 60:.1f}',
               'battles': self.runs_done, 'target': self.cfg.runs, 'leif': self.leif_used,
               'outcome': self.outcome or '', 'result': self.result or '', 'mode': self.cfg.mode}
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
                    small = small_gray(img)
                    if last_small is None or (np.abs(small - last_small).mean() > self.CHANGE
                                               and time.time() - last_saved_at > self.MIN_GAP):
                        self._save(img, 'screen')
                        last_small, last_saved_at = small, time.time()
                    last = img
        self.on_log(t('rec_end', n=self.saved, folder=self.folder), 'info')


def selftest():
    v = Vision()

    def load(*parts):
        return load_frame(os.path.join(CALIB, *parts))

    common = os.path.join(os.path.dirname(ROOT), 'calib', 'game_common', 'epic_seven_1.0.1057')

    ready, popup, other = load('epic_seven_1.0.1057', 'ready_960x540.png'), \
        load('epic_seven_1.0.1057', 'insufficient_energy_960x540.png'), \
        load('epic_seven_1.0.1057', 'stage_view_story_960x540.png')
    info = v.energy_popup(popup)
    checks = {
        'ready: ready': v.ready_state(ready) == 'ready',
        'ready: not energy popup': v.energy_popup_state(ready) is None,
        'popup: ready covered': v.ready_state(popup) == 'covered',
        'popup: energy popup': v.energy_popup_state(popup) == 'energy_popup',
        'popup: layout_ok': info.layout_ok,
        'popup: leif_selected': info.leif_selected,
        'quests: not ready': v.ready_state(other) is None,
        'quests: not energy popup': v.energy_popup_state(other) is None,
    }
    x0, y0, x1, y1 = PE_LEIF_BOX
    swapped = popup.copy()
    left = popup[y0 - 8:y1 + 8, x0 - 8:x1 + 8].copy()
    right = popup[y0 - 8:y1 + 8, x0 - 8 + PE_STONE_DX:x1 + 8 + PE_STONE_DX].copy()
    swapped[y0 - 8:y1 + 8, x0 - 8:x1 + 8] = right
    swapped[y0 - 8:y1 + 8, x0 - 8 + PE_STONE_DX:x1 + 8 + PE_STONE_DX] = left
    checks['swapped: not leif_selected'] = not v.energy_popup(swapped).leif_selected
    plain = popup.copy()
    plain[y0 - 8:y1 + 8, x0 - 8:x1 + 8] = popup[y0 - 8:y1 + 8, x0 - 8 + PE_STONE_DX:x1 + 8 + PE_STONE_DX]
    plain[239:298, 293:358] = popup[239:298, 293:358]
    checks['no border: layout_ok'] = v.energy_popup(plain).layout_ok
    checks['no border: not leif_selected'] = not v.energy_popup(plain).leif_selected
    battle_imgs = ('battle_auto_on_960x540.png', 'battle_auto_off_960x540.png',
                   'battle_repeat_1920x1080.png', 'friendly_explore_1920x1080.png')
    battle_dir = {n: common if n.startswith('battle_auto_') else 'epic_seven_1.0.1057' for n in battle_imgs}
    wrong = [f'{n}: {v.screen(load(battle_dir[n], n))}' for n in battle_imgs
             if v.screen(load(battle_dir[n], n)) is not None]
    checks['battle: none recognized'] = not wrong
    for w in wrong:
        print('  wrong battle frame', w)
    live = load('epic_seven_1.0.1057', 'insufficient_energy_960x540.png')
    checks['insufficient: energy popup'] = v.energy_popup_state(live) == 'energy_popup'
    checks['insufficient: leif_selected'] = v.energy_popup(live).leif_selected
    st_info = load('epic_seven_1.0.1057', 'stage_ready_960x540.png')
    checks['stage info: stage'] = v.screen(st_info) == 'stage'
    sup = load('epic_seven_1.0.1057', 'supporter_960x540.png')
    checks['supporter: screen'] = v.screen(sup) == 'supporter'
    checks['supporter: is_screen'] = v.is_screen(sup, 'supporter')
    rec2 = os.path.join(CALIB, 'record_20261125_162412')
    want2 = {1: 'stage', 2: 'stage', 3: None, 4: 'supporter', 5: 'supporter', 7: 'ready'}
    for n, want in want2.items():
        paths = glob.glob(os.path.join(rec2, f'{n:04d}_*.png'))
        if paths:
            checks[f'stage record frame {n}: {want}'] = v.screen(load_frame(paths[0])) == want
    friend = load('epic_seven_1.0.1057', 'friend_request_960x540.png')
    checks['friend popup: friend'] = v.screen(friend) == 'friend'
    checks['energy popup: not friend'] = v.screen(popup) == 'energy_popup'
    quick = load('epic_seven_1.0.1057', 'quick_battling_960x540.png')
    checks['quick battling: quick'] = v.screen(quick) == 'quick'
    checks['normal ready: not quick'] = v.screen(ready) == 'ready'
    hard = load('epic_seven_1.0.1057', 'ready_2_1620x1080.png')
    checks['hard stage: ready'] = v.screen(hard) == 'ready'
    checks['hunt: clear'] = v.screen(load('epic_seven_1.0.1057', 'clear_hunt_1920x1080.png')) == 'clear'
    story = common
    scene = load(story, 'story_dialog_skip_960x540.png')
    checks['story scene: skip button'] = v.screen(scene) == 'skip'
    point = v.skip_point(scene)
    checks['skip button: point on the button'] = point is not None and abs(point[0] - 916) <= 6
    checks['skip popup: story_skip'] = v.screen(load(story, 'skip_popup_story_960x540.png')) == 'story_skip'
    checks['dark stage info: stage'] = v.screen(
        load('epic_seven_1.0.1057', 'stage_roman_1_960x540.png')) == 'stage'
    nosup = load('epic_seven_1.0.1057', 'ready_no_supporter_960x540.png')
    checks['no supporter: ready'] = v.screen(nosup) == 'ready'
    pop = load('epic_seven_1.0.1057', 'tap_close_friendship_960x540.png')
    checks['friendship popup: tap_close'] = v.screen(pop) == 'tap_close'
    checks['friendship popup: point on text'] = (v.tap_close_point(pop) or (0, 0))[0] in range(536, 602)
    tc_im = load('epic_seven_1.0.1057', 'tap_close_960x540.png')
    checks['tap_close: tap_close'] = v.screen(tc_im) == 'tap_close'
    ru_im = load('epic_seven_1.0.1057', 'rank_up_960x540.png')
    checks['rank_up: screen'] = v.screen(ru_im) == 'rank_up' and v.is_screen(ru_im, 'rank_up')
    st_tut = load(common, 'skip_tutorial_battle_auto_speed_960x540.png')
    st_tut_pt = v.skip_tutorial_point(st_tut)
    checks['skip_tutorial: screen'] = v.screen(st_tut) == 'skip_tutorial' and v.is_screen(st_tut, 'skip_tutorial')
    checks['skip_tutorial: point'] = st_tut_pt is not None and abs(st_tut_pt[0] - 871) <= 4 and abs(st_tut_pt[1] - 25) <= 4
    qm_im = load('epic_seven_1.0.1057', 'quick_menu_960x540.png')
    qm_pt = v.quick_menu_close_point(qm_im)
    checks['quick_menu: screen'] = v.screen(qm_im) == 'quick_menu' and v.is_screen(qm_im, 'quick_menu')
    checks['quick_menu: point'] = qm_pt is not None and abs(qm_pt[0] - 930) <= 4 and abs(qm_pt[1] - 24) <= 4
    sq = load('epic_seven_1.0.1057', 'ready_start_quest_960x540.png')
    checks['start quest: ready'] = v.screen(sq) == 'ready'
    no_pet = load('regressions', 'ready_no_pet_960x540.png')
    if no_pet is None:
        print('  skipped: ready_no_pet_960x540.png is missing')
    else:
        checks['no pet: ready'] = v.screen(no_pet) == 'ready' and v.is_screen(no_pet, 'ready')
        checks['no pet: ready_state'] = v.ready_state(no_pet) == 'ready'
    green_sq = load('epic_seven_1.0.1057', 'ready_start_quest_green_960x540.png')
    if green_sq is None:
        print('  skipped: ready_start_quest_green_960x540.png is missing')
    else:
        checks['green start quest: ready'] = v.screen(green_sq) == 'ready' and v.is_screen(green_sq, 'ready')
        checks['green start quest: ready_state'] = v.ready_state(green_sq) == 'ready'
    for fname in ('stage_view_story_960x540.png', 'stage_view_story_2_1620x1080.png'):
        checks[f'view story ({fname[:31]}): stage'] = v.screen(load('epic_seven_1.0.1057', fname)) == 'stage'
    for fname in ('friendly_3way_960x540.png', 'friendly_4way_960x540.png'):
        im_fs = load('epic_seven_1.0.1057', fname)
        d_fs = v.friendly_dir(im_fs)
        checks[f'{fname[:28]}: friendly_dir'] = v.screen(im_fs) == 'friendly_dir'
        checks[f'{fname[:28]}: red dir N'] = d_fs is not None and d_fs[0] == 'N' and d_fs[2] is True
    im_de = load('epic_seven_1.0.1057', 'friendly_dead_end_960x540.png')
    checks['friendly dead_end: W'] = v.screen(im_de) == 'friendly_dir' and (v.friendly_dir(im_de) or (None,))[0] == 'W'
    checks['friendly clear_portal'] = v.screen(load('epic_seven_1.0.1057', 'friendly_portal_960x540.png')) == 'clear_portal'
    checks['friendly clear_portal_popup'] = v.screen(
        load('epic_seven_1.0.1057', 'friendly_portal_popup_960x540.png')) == 'clear_portal_popup'
    checks['friendly clear'] = v.screen(load('epic_seven_1.0.1057', 'clear_2_2400x1080.png')) == 'clear'
    for fname in ('ready_hunt_960x540.png', 'ready_altar_960x540.png'):
        im_ns = load('epic_seven_1.0.1057', fname)
        checks[f'{fname[:-12]}: ready'] = v.screen(im_ns) == 'ready'
    for fname in ('inv_full_hero_960x540.png', 'inv_full_artifact_960x540.png'):
        checks[f'{fname[:-12]}: inventory_full'] = v.screen(load('epic_seven_1.0.1057', fname)) == 'inventory_full'
    checks['connection unlocked'] = v.screen(
        load('epic_seven_1.0.1057', 'connection_unlocked_960x540.png')) == 'connection_unlocked'
    st_im = load('epic_seven_1.0.1057', 'ready_story_team_960x540.png')
    checks['story team'] = v.screen(st_im) == 'story_team' and v.story_team_has_empty(st_im)
    checks['battle auto off'] = v.battle_auto_off_point(load(common, 'battle_auto_off_960x540.png')) is not None
    checks['battle auto on: not off'] = v.battle_auto_off_point(load(common, 'battle_auto_on_960x540.png')) is None
    print(f'popup info: {info}')
    for name, ok in checks.items():
        print(f'{"OK  " if ok else "FAIL"} {name}')
    return all(checks.values())


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        sys.exit(0 if selftest() else 1)
    if '--record' in sys.argv:
        os.makedirs(LOGS, exist_ok=True)
        if os.path.exists(Recorder.STOP_FLAG):
            os.remove(Recorder.STOP_FLAG)
        gw = GameWindow()
        if not gw.find():
            sys.exit(t('err_no_window'))
        rec = Recorder(gw, on_log=lambda m, _l: print(m, flush=True))
        rec._run()
