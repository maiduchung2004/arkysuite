"""Repeat Battle (Specialty Change) - engine đánh lặp một bàn cho các nhiệm vụ Specialty Change của Epic Seven
bản Steam (PC client).

- Chụp màn hình ngầm bằng PrintWindow, click ngầm bằng PostMessage (giống tool Secret Shop).
- Mọi tọa độ tính trên khung chuẩn 966x543 rồi quy đổi theo kích thước cửa sổ hiện tại.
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
import pywintypes
import win32api
import win32con
import win32gui
import win32ui

from i18n import t

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get('ARKYSUITE_DATA') or ROOT         # bản .exe của Arkysuite: %LOCALAPPDATA%\Arkysuite\auto-repeat-battle
ASSETS = os.path.join(ROOT, 'assets')
LOGS = os.path.join(DATA, 'logs')
CALIB = os.path.join(DATA, 'calib')
SETTINGS = os.path.join(DATA, 'settings.json')

# ---------------------------------------------------------------- Bố cục (khung chuẩn 966x543)
BASE_W, BASE_H = 966, 543
READY_TITLE_REGION = (0, 0, 140, 60)
START_REGION = (780, 465, 925, 530)
START_BTN = (850, 498)
# bàn có ô chọn độ khó (Hard, 26/11) đẩy supporter + công tắc AUTO xuống ~26 px -> vùng tìm cao hơn
AUTO_REGION = (520, 385, 690, 465)
NO_SUPPORTER_REGION = (520, 300, 690, 470)   # ô Supporter trống ở chỗ supporter + công tắc AUTO
# Popup Purchase Energy (đo trên ảnh 25/11 của người dùng)
PE_SUBTITLE_REGION = (260, 155, 710, 215)  # dòng chữ chung của popup Purchase / Insufficient Energy
PE_BUTTONS_REGION = (300, 380, 670, 450)
PE_LEIF_REGION = (280, 225, 380, 315)      # icon Leif phải nằm trong ô lựa chọn trái
PE_STONE_REGION = (495, 225, 595, 315)     # icon Skystone phải nằm trong ô lựa chọn phải
PE_LEIF_BOX = (287, 232, 461, 329)         # viền ô lựa chọn Leif (trái, phải, trên, dưới); ô Skystone lệch +216
PE_STONE_DX = 216
PE_LEIF_OPTION = (375, 275)                # bấm vào ô Leif để chọn
PE_CANCEL = (402, 415)
PE_BUY = (563, 415)
# Sau trận (đo trên bản ghi 25/11): CLEAR (chạm để qua) -> MVP (Confirm) -> Try again -> Select Supporter
# (Select Team) -> Ready (Start)
CLEAR_REGION = (365, 295, 610, 380)
CLEAR_TOP_REGION = (365, 170, 610, 265)     # bàn không có Stage Mission: chữ CLEAR nhỏ hơn, nằm cao hơn (26/11)
CLEAR_TAP = (700, 250)                     # chạm vào vùng trống trên màn CLEAR
RESULT_CONFIRM_REGION = (790, 455, 966, 543)
RESULT_DETAILS_REGION = (675, 455, 840, 543)
RESULT_CONFIRM = (880, 497)
TRY_AGAIN_REGION = (830, 465, 966, 535)
LEAVE_LOBBY_REGION = (0, 455, 290, 543)
TRY_AGAIN = (890, 498)
SUPPORTER_TITLE_REGION = (140, 40, 380, 115)
SELECT_TEAM_REGION = (735, 465, 900, 543)
SELECT_TEAM = (815, 501)
SUPPORTER_LOADING_REGION = (300, 320, 570, 400)
# Màn thông tin bàn đánh (chọn bàn trong Episode): nút Ready -> Select Supporter -> màn xếp đội (đo 25/11)
STAGE_READY_REGION = (770, 460, 966, 543)
STAGE_ICONS_REGION = (590, 455, 770, 543)
STAGE_READY = (848, 500)
# Màn xếp đội ở chế độ Quick Battling (25/11): bấm nút sấm sét (911-953 x 479-523) để tắt, về lại nút Start.
# Không bao giờ bấm nút "Quick Battling" bên trái nó. Nút sấm sét nhỏ: lệch ngẫu nhiên chỉ ±8.
QUICK_REGION = (780, 455, 966, 543)
QUICK_TOGGLE = (932, 501)
QUICK_SPREAD = (8, 8)
# Popup "Friend" sau trận có supporter (25/11): mời kết bạn -> luôn bấm Cancel (nút 328-476 x 377-420)
FRIEND_TITLE_REGION = (400, 95, 570, 170)
FRIEND_TEXT_REGION = (300, 160, 670, 235)
FRIEND_BUTTONS_REGION = (290, 355, 680, 445)
FRIEND_CANCEL = (402, 398)
# Popup báo tin có dòng "Tap to close." (tăng cấp thân thiết, ...): vị trí có thể khác nhau tuỳ popup -> tìm rộng
TAP_CLOSE_REGION = (250, 120, 720, 530)
# Cảnh truyện giữa lúc auto (26/11): bấm "Skip >" góc trên phải, rồi Confirm ở popup "Are you sure you want to skip the
# story?" (Cancel 327-477 / Confirm 490-639 x 325-370). Nút Skip nhỏ: lệch ngẫu nhiên tối đa ±8 / ±6.
# Nhận diện chính nút "Skip >" (chữ trắng) ở góc trên phải rồi bấm vào đúng chỗ tìm thấy (người dùng 26/11: dựa vào nút
# Skip, không dựa vào cảnh truyện). Vùng tìm rộng cả góc phải để nút lệch chỗ vẫn thấy.
SKIP_CORNER_REGION = (640, 0, 966, 90)
STORY_SPREAD = (8, 6)
SKIP_TEXT_REGION = (310, 210, 660, 280)
SKIP_BUTTONS_REGION = (300, 305, 670, 390)
SKIP_CONFIRM = (564, 347)
# Game mất kết nối (giống Secret Shop, ảnh 15/11): màn hình tối + vòng xoay chờ server (~8 s), rồi dải xanh ngang màn
# hình "There was a connection error. Please try to connect again." -> chạm vào dải để game kết nối lại. Dải là lớp phủ
# chung của game, cùng vị trí trên mọi màn. Nhận theo hình dạng / màu (không theo chữ).
CONN_EDGES = (155, 386)                  # viền xám sáng trên / dưới của dải, chạy suốt chiều ngang
CONN_BAND_ROW = 370                      # trong dải: xanh dương (B > R) suốt chiều ngang
CONN_PLAIN_Y = (300, 378)                # nửa dưới dải không có nút
CONNECTION_TAP = (200, 270)              # chạm để kết nối lại (trên dải, không phải nút nào)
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
SETTLE = {'result': 0.8}   # chờ ngần ấy giây sau khi màn hiện rồi mới bấm nút (màn MVP có hiệu ứng mở đầu)
# Confirm được nhận thì màn MVP biến mất sau ~0.27 s (mọi trận đã ghi) -> bị bỏ qua thì bấm lại sau 1.2 s, không chờ 2.5 s
ACT_RETRY_STATE = {'result': 1.2}
SETTLE_DEFAULT = 0.3
GONE_HOLD = 1.5            # rời sang màn lạ: màn cũ phải biến mất liên tục ngần ấy giây (hiệu ứng chạm che nút)
# màn CLEAR: chạm lần đầu sau ngần ấy giây. Đo 26/11: chạm lúc 0.49 / 0.63 / 0.89 s đều được nhận (6/6); 0.4 -> ~0.6 s
CLEAR_FIRST = 0.4
CLEAR_DELAY = 1.5          # ... chưa qua màn thì chạm lại sau mỗi ngần ấy giây
LOOP_SLEEP = 0.1           # nghỉ giữa hai lần xem màn hình trong vòng lặp chính
CLEAR_TAPS = 8
POPUP_TAPS = 8             # popup "Tap to close." nối tiếp nhau: đóng tối đa ngần ấy cái liền
UNKNOWN_LIMIT = 60.0      # ngoài lúc đang đánh: không nhận ra màn nào quá ngần ấy giây (kể cả màn có chuyển động) -> dừng
STATIC_LIMIT = 30.0        # màn hình lạ đứng yên quá ngần ấy giây (thua trận, popup lạ...) -> dừng
STILL_DIFF = 2.0           # chênh lệch trung bình (ảnh xám thu nhỏ) dưới mức này = đứng yên
# màn Ready bị phủ tối mà không phải popup đã biết quá ngần ấy giây -> dừng. Trước 4 s; nâng lên 12 s vì vòng xoay chờ
# server cũng phủ tối màn Ready ~8 s trước khi game báo mất kết nối.
UNKNOWN_POPUP_WAIT = 12.0
CLICK_MOVE_DELAY = 0.04
CLICK_HOLD = 0.12
MIN_CONTENT_W = 720
POINTER_STILL = 1.0
POINTER_TIMEOUT = 10.0
ENERGY_PER_LEIF = 80
MIN_SHARP_W = 960          # cửa sổ game hẹp hơn mức này hoặc không đúng 16:9 thì tự đổi cỡ khi bắt đầu chạy
WINDOW_SIZES = [(960, 540), (1024, 576), (1280, 720), (1600, 900), (1920, 1080)]
DEFAULT_SIZE = (1280, 720)
# "Nhịp click ngẫu nhiên": thời gian chờ trước mỗi click thành ngẫu nhiên trong [chờ, chờ + TAP_JITTER] (chờ ổn định
# của màn, ít nhất TAP_DELAY[0]) thay vì cộng thêm 0.1-0.2 giây vào mọi lần chờ; giữ chuột lâu / nhanh hơn một chút
TAP_DELAY = (0.10, 0.20)
TAP_JITTER = 0.15
TAP_HOLD = (0.10, 0.20)
# "Vị trí click ngẫu nhiên": lệch tối đa (x, y) trên khung chuẩn. Đo 25/11: mọi nút tool bấm rộng >= 145 và cao >= 44
# (Start, Try again, Confirm, Select Team, Buy, Cancel), ô Leif 174 x 97 và cách ô Skystone 42 -> ±40 / ±10 vẫn nằm
# trong nút, cách mép >= 30 ngang, >= 12 dọc.
TAP_OFFSET = (40, 10)
HISTORY = os.path.join(LOGS, 'history.csv')
# Chẩn đoán (giống Secret Shop): luôn giữ ~15 giây khung hình gần nhất trong bộ nhớ (30 khung, mỗi 0.5 s, JPEG) và lưu
# ra logs/diag/run_*/ khi tool dừng vì lỗi; chỉ giữ ảnh của DIAG_KEEP_RUNS lần lỗi gần nhất.
RECENT_FRAMES, RECENT_EVERY = 30, 0.5
DIAG = os.path.join(LOGS, 'diag')
DIAG_KEEP_RUNS = 5
HISTORY_FIELDS = ['started', 'minutes', 'battles', 'target', 'leif', 'outcome', 'result']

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


class BotError(Exception):
    """Lỗi khiến bot phải dừng (màn hình lạ, thao tác không có tác dụng...)."""


class StopRequested(Exception):
    """Người dùng bấm Dừng (không phải lỗi)."""


class Finished(Exception):
    """Dừng bình thường (hết Energy, đạt giới hạn Leif...)."""


# ================================================================== Cửa sổ game
class GameWindow:
    TITLES = ('Epic Seven', '에픽세븐')

    def __init__(self):
        self.hwnd = 0

    def find(self) -> bool:
        found = []

        def cb(h, _):
            if win32gui.IsWindowVisible(h) and win32gui.GetWindowText(h) in self.TITLES:
                found.append((win32gui.GetClassName(h) == 'GLFW30', h))

        win32gui.EnumWindows(cb, None)
        found.sort(reverse=True)  # ưu tiên cửa sổ GLFW của bản Steam
        self.hwnd = found[0][1] if found else 0
        return bool(self.hwnd)

    def alive(self) -> bool:
        return bool(self.hwnd) and win32gui.IsWindow(self.hwnd)

    def minimized(self) -> bool:
        return bool(win32gui.IsIconic(self.hwnd))

    def restore_no_focus(self):
        win32gui.ShowWindow(self.hwnd, win32con.SW_SHOWNOACTIVATE)

    def set_topmost(self, on):
        """Ghim / bỏ ghim cửa sổ game lên trên mọi cửa sổ khác (không chiếm focus). Trả về True nếu được."""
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
        """Đổi vùng hiển thị (client) của cửa sổ game thành w x h (như tool Secret Shop): giữ vị trí nếu được, không
        chiếm focus, không để tràn ra ngoài màn hình. `shrink`: màn hình không đủ chỗ thì dùng kích thước 16:9 lớn nhất
        vừa màn hình (nếu vẫn rộng ít nhất MIN_SHARP_W). Trả về None nếu được, hoặc khoá chữ lỗi (i18n)."""
        if self.minimized() or win32gui.GetWindowLong(self.hwnd, win32con.GWL_STYLE) & win32con.WS_MAXIMIZE:
            self.restore_no_focus()
        if not win32gui.GetWindowLong(self.hwnd, win32con.GWL_STYLE) & win32con.WS_CAPTION:
            return 'size_fail_fullscreen'
        left, top, right, bottom = win32gui.GetWindowRect(self.hwnd)
        _, _, cw, ch = win32gui.GetClientRect(self.hwnd)
        fw, fh = right - left - cw, bottom - top - ch                   # viền + thanh tiêu đề
        monitor = win32api.MonitorFromWindow(self.hwnd, win32con.MONITOR_DEFAULTTONEAREST)
        ml, mt, mr, mb = win32api.GetMonitorInfo(monitor)['Work']
        if shrink and (w + fw > mr - ml or h + fh > mb - mt):
            fit = min(w, mr - ml - fw, (mb - mt - fh) * 16 // 9)
            fit -= fit % 16                                             # 16:9 chẵn điểm ảnh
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
        """Vị trí chuột thật nếu nó đang nằm trên cửa sổ game (không bị cửa sổ khác che), ngược lại None."""
        try:
            pos = win32gui.GetCursorPos()
            under = win32gui.WindowFromPoint(pos)
        except pywintypes.error:
            return None
        return pos if under and ctypes.windll.user32.GetAncestor(under, 2) == self.hwnd else None   # GA_ROOT

    def _post(self, msg, wparam, lparam):
        try:
            win32gui.PostMessage(self.hwnd, msg, wparam, lparam)
        except pywintypes.error as e:
            if e.winerror == 5:
                raise BotError(t('err_need_admin')) from None
            raise

    def _content_rect(self):
        """Vùng hiển thị game (16:9) bên trong client, phòng khi có viền đen."""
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
        """Ảnh BGR đã chuẩn hóa về 966x543, hoặc None nếu không chụp được."""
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
        """Tọa độ màn hình -> tọa độ trên khung chuẩn (None nếu nằm ngoài vùng game)."""
        rect = self._content_rect()
        if rect is None:
            return None
        ox, oy, w, h, _, _ = rect
        cx, cy = win32gui.ScreenToClient(self.hwnd, (sx, sy))
        bx, by = (cx - ox) * BASE_W / w, (cy - oy) * BASE_H / h
        return (round(bx), round(by)) if 0 <= bx < BASE_W and 0 <= by < BASE_H else None

    def click(self, bx, by, hold=CLICK_HOLD):
        rect = self._content_rect()
        if rect is None:
            raise BotError(t('err_no_rect'))
        ox, oy, w, h, _, _ = rect
        lp = win32api.MAKELONG(int(ox + bx * w / BASE_W), int(oy + by * h / BASE_H))
        self._post(win32con.WM_MOUSEMOVE, 0, lp)
        time.sleep(CLICK_MOVE_DELAY)
        self._post(win32con.WM_MOUSEMOVE, 0, lp)
        self._post(win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, lp)
        time.sleep(hold)
        self._post(win32con.WM_MOUSEMOVE, win32con.MK_LBUTTON, lp)
        self._post(win32con.WM_LBUTTONUP, 0, lp)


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
    NAMES = ('ready_title', 'start_btn', 'auto_on', 'no_supporter', 'pe_subtitle', 'pe_leif', 'pe_stone', 'pe_buttons',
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

    def _mark(self, img, name, region):
        """(độ khớp, độ sáng so với ảnh mẫu) - popup phủ tối màn hình nhưng hình dạng vẫn khớp."""
        tmpl = self.t[name]
        score, (x, y) = self.best(img, tmpl, region)
        th, tw = tmpl.shape[:2]
        return score, img[y:y + th, x:x + tw].mean() / max(1.0, tmpl.mean())

    def ready_state(self, img):
        """'ready': màn Ready không bị che; 'covered': màn Ready bị popup / vòng chờ phủ tối; None: màn khác."""
        s1, b1 = self._mark(img, 'ready_title', READY_TITLE_REGION)
        s2, b2 = self._mark(img, 'start_btn', START_REGION)
        if s1 < SCREEN_THRESHOLD or s2 < SCREEN_THRESHOLD:
            return None
        return 'ready' if min(b1, b2) > COVERED_BRIGHT else 'covered'

    def _bright_match(self, img, name, region):
        score, bright = self._mark(img, name, region)
        return score >= SCREEN_THRESHOLD and bright > COVERED_BRIGHT

    @staticmethod
    def is_connection_error(img):
        """Dải xanh "There was a connection error. Please try to connect again." của game (chép từ Secret Shop)."""
        x = slice(20, BASE_W - 20)

        def edge(y):    # sáng nhất trong ±3px (mọi cỡ cửa sổ), cột tối nhất trên cả chiều ngang
            return img[y - 3:y + 3, x].astype(np.float32).mean(axis=2).max(axis=0).min()
        b, _, r = img[CONN_BAND_ROW, x].astype(np.float32).T
        return bool(edge(CONN_EDGES[0]) > 35 and edge(CONN_EDGES[1]) > 35 and (b - r).min() > 25
                    and img[CONN_PLAIN_Y[0]:CONN_PLAIN_Y[1], x].max() < 115)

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

    def skip_point(self, img):
        '''Tâm nút "Skip >" ở góc trên phải nếu đang hiện (sáng: popup phủ lên làm tối nút), ngược lại None.'''
        score, bright = self._mark(img, 'skip_btn', SKIP_CORNER_REGION)
        if score < SCREEN_THRESHOLD or bright <= COVERED_BRIGHT:
            return None
        _, (x, y) = self.best(img, self.t['skip_btn'], SKIP_CORNER_REGION)
        th, tw = self.t['skip_btn'].shape[:2]
        return x + tw // 2, y + th // 2

    def tap_close_point(self, img):
        """Tâm dòng "Tap to close." nếu đang có popup báo tin, ngược lại None."""
        score, (x, y) = self.best(img, self.t['tap_close'], TAP_CLOSE_REGION)
        if score < SCREEN_THRESHOLD:
            return None
        th, tw = self.t['tap_close'].shape[:2]
        return x + tw // 2, y + th // 3          # giữa dòng chữ (mũi tên nằm ở phần dưới ảnh mẫu)

    def is_ready(self, img):
        return self.ready_state(img) == 'ready'

    def auto_on(self, img):
        score, bright = self._mark(img, 'auto_on', AUTO_REGION)
        return score >= SCREEN_THRESHOLD and bright > COVERED_BRIGHT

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
    runs: int = 10                       # số trận cần đánh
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
    sound: bool = True                   # âm báo khi chạy xong
    tracker: bool = True                 # thu nhỏ thành thanh theo dõi khi chạy
    app_pos: list = None                 # vị trí cửa sổ tool lần trước
    tracker_pos: list = None             # vị trí thanh theo dõi lần trước
    language: str = 'en'                 # ngôn ngữ giao diện + nhật ký: 'en' (mặc định) / 'vi'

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
class RepeatBot:
    def __init__(self, window: GameWindow, settings: Settings, on_log=None, on_update=None, vision=None):
        self.win = window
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
                    self.win.restore_no_focus()
                    self._stop.wait(1.0)        # game vẽ lại khung hình sau khi được mở lại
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
        deadline = time.time() + timeout
        since = None
        while time.time() < deadline:
            now = self.vision.screen(self.grab())
            if now == state:
                since = None
            elif now is not None:
                self.trace(f'{state} -> {now}')
                return True
            else:
                since = since or time.time()
                if time.time() - since >= hold:
                    self.trace(f'{state} -> ?')
                    return True
            time.sleep(0.05)
        return False

    def act(self, point, state, what, spread=TAP_OFFSET):
        """Bấm nút của màn `state` rồi chờ màn đó biến mất; vẫn còn thì bấm lại 1 lần, rồi dừng."""
        is_state = lambda im: self.vision.screen(im) == state
        # Nút vừa hiện có thể chưa nhận cú bấm (25/11: Confirm bấm ngay khi màn MVP hiện thì không có tác dụng)
        self.pause(SETTLE.get(state, SETTLE_DEFAULT))
        for attempt in range(ACT_ATTEMPTS):
            if not self.click(point, is_state, what, strict=False, spread=spread):
                return                              # màn hình đã tự đổi: để vòng lặp xem lại
            retry = ACT_RETRY_STATE.get(state, ACT_RETRY)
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

    def done(self):
        return self.runs_done >= self.cfg.runs

    def time_up(self):
        """Đã chạy quá giới hạn thời gian (không tính lúc tạm dừng; chỉ xét giữa hai trận: trận đang đánh luôn được
        đánh xong)."""
        return self.cfg.max_minutes > 0 and self.elapsed() >= self.cfg.max_minutes * 60

    # --- vòng chạy
    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    @staticmethod
    def _small(img):
        return cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (240, 135), interpolation=cv2.INTER_AREA).astype(
            np.int16)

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
        buy = t('buy_on', max=self.cfg.max_leif or t('unlimited')) if self.cfg.buy_energy_with_leif else t('buy_off')
        self.log(t('log_begin', runs=self.cfg.runs, buy=buy))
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
                self.trace(f'screen {s}')
                last_screen = s
            if s is not None:
                known_at = time.time()
            small = self._small(img)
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
            elif s == 'friend':
                self.log(t('log_friend_cancel'))
                self.act(FRIEND_CANCEL, 'friend', 'Cancel')
            elif s in ('ready', 'try_again', 'supporter', 'stage', 'quick'):
                # Màn thua cũng có nút Try again (26/11): trận vừa bấm Start mà kết thúc ở Try again, không qua màn CLEAR
                # -> coi là thua, dừng hẳn (người dùng chọn: thua thì dừng), không bấm Try again
                if s == 'try_again' and in_battle and not clear_seen:
                    raise BotError(t('err_defeat') + t('image', path=self.save_debug(img, 'defeat')))
                if self.done():
                    raise Finished(t('done_runs', runs=self.runs_done))
                if self.time_up():
                    raise Finished(t('done_time', mins=f'{self.cfg.max_minutes:g}', runs=self.runs_done))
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
                    self.log(t('log_started', n=self.runs_done + 1, total=self.cfg.runs))
                elif s == 'try_again':
                    self.act(TRY_AGAIN, 'try_again', 'Try again')
                elif s == 'stage':
                    self.act(STAGE_READY, 'stage', 'Ready')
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
                    self.log(t('log_won', n=self.runs_done, total=self.cfg.runs,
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
            self._stop.wait(0.3 if in_battle and s is None else LOOP_SLEEP)    # đang đánh: xem thưa hơn cho nhẹ máy; bấm Dừng thì thôi chờ ngay

    def _run(self):
        keep_awake(True)
        self.started = datetime.now()
        failed = False
        try:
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
                    small = self._small(img)
                    if last_small is None or (np.abs(small - last_small).mean() > self.CHANGE
                                               and time.time() - last_saved_at > self.MIN_GAP):
                        self._save(img, 'screen')
                        last_small, last_saved_at = small, time.time()
                    last = img
        self.on_log(t('rec_end', n=self.saved, folder=self.folder), 'info')


# ================================================================== Tự kiểm tra (offline)
def selftest():
    """Kiểm tra nhận diện trên ảnh hiệu chỉnh (không đụng tới game)."""
    v = Vision()
    folder = os.path.join(CALIB, 'user_20261125')

    def load(name):
        img = imread(os.path.join(folder, name))
        return cv2.resize(img, (BASE_W, BASE_H), interpolation=cv2.INTER_AREA)

    ready, popup, other = load('ready.png'), load('purchase_energy.png'), load('sc_quests.png')
    info = v.energy_popup(popup)
    checks = {
        'ready: is_ready': v.is_ready(ready),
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
    plain[240:300, 295:360] = popup[240:300, 295:360]
    checks['no border: layout_ok'] = v.energy_popup(plain).layout_ok
    checks['no border: not leif_selected'] = not v.energy_popup(plain).leif_selected
    # Bản ghi một trận thắng 25/11: mỗi khung phải được nhận đúng màn (khung không liệt kê = đang đánh / chuyển cảnh)
    rec = os.path.join(CALIB, 'record_20261125_085053')
    expect = {1: 'ready', 2: 'ready', 3: 'ready', 37: 'clear', 38: 'clear', 40: 'result', 41: 'result',
              42: 'result', 43: 'try_again', 45: 'supporter', 47: 'ready', 48: 'ready'}
    loose = {36, 39, 44, 46}        # khung chuyển cảnh / hiệu ứng chạm che nút: chấp nhận None hoặc màn kề bên
    wrong = []
    for path in sorted(glob.glob(os.path.join(rec, '0*.png'))):
        n = int(os.path.basename(path)[:4])
        got = v.screen(imread(path))
        if n in loose:
            print(f'  frame {n:2d}: {got}')
        elif got != expect.get(n):
            wrong.append(f'{n}: {got} (expected {expect.get(n)})')
    checks['record: every frame classified'] = not wrong
    for w in wrong:
        print('  wrong frame', w)
    # Popup thật khi bấm Start lúc thiếu Energy (25/11): tiêu đề "Insufficient Energy"
    live = imread(os.path.join(CALIB, 'live_20261125_energy', 'insufficient_energy.png'))
    checks['insufficient: is_energy_popup'] = v.is_energy_popup(live)
    checks['insufficient: leif_selected'] = v.energy_popup(live).leif_selected
    # Bản ghi vào màn xếp đội từ màn thông tin bàn đánh (25/11)
    rec2 = os.path.join(CALIB, 'record_20261125_162412')
    want2 = {1: 'stage', 2: 'stage', 3: None, 4: 'supporter', 5: 'supporter', 7: 'ready'}
    for n, want in want2.items():
        path = glob.glob(os.path.join(rec2, f'{n:04d}_*.png'))[0]
        checks[f'stage record frame {n}: {want}'] = v.screen(imread(path)) == want
    # Popup "Friend" mời kết bạn với supporter (25/11): nhận là 'friend', không nhầm với popup mua Energy (cũng Cancel)
    friend = imread(os.path.join(CALIB, 'live_20261125_popups', 'friend_request.png'))
    checks['friend popup: friend'] = v.screen(friend) == 'friend'
    checks['energy popup: not friend'] = v.screen(popup) == 'energy_popup'
    # Màn xếp đội ở chế độ Quick Battling (25/11): nhận là 'quick', không phải 'ready' / màn lạ
    quick = imread(os.path.join(CALIB, 'live_20261125_popups', 'quick_battling.png'))
    checks['quick battling: quick'] = v.screen(quick) == 'quick'
    checks['normal ready: not quick'] = v.screen(ready) == 'ready'
    # Bàn Hard (26/11): ô chọn độ khó đẩy công tắc AUTO xuống thấp hơn
    hard = imread(os.path.join(CALIB, 'live_20261126_hard', 'ready_hard.png'))
    checks['hard stage: ready'] = v.screen(hard) == 'ready'
    checks['hard stage: auto on'] = v.auto_check(hard) == 'on'
    # ... và màn CLEAR không có Stage Mission: chữ CLEAR nhỏ hơn, nằm cao hơn
    checks['hard stage: clear'] = v.screen(imread(os.path.join(CALIB, 'live_20261126_hard', 'clear_top.png'))) == 'clear'
    # Cảnh truyện giữa lúc auto + popup xác nhận bỏ qua (26/11); popup không được nhầm với dải mất kết nối
    story = os.path.join(CALIB, 'user_20261126_story')
    checks['story scene: skip button'] = v.screen(imread(os.path.join(story, 'story.png'))) == 'skip'
    checks['dark story scene: skip button'] = v.screen(imread(os.path.join(story, 'story2.png'))) == 'skip'
    checks['battle cutscene: skip button'] = v.screen(
        imread(os.path.join(CALIB, 'live_20261126_story', 'battle_cutscene.png'))) == 'skip'
    checks['skip button: point on the button'] = v.skip_point(imread(os.path.join(story, 'story.png'))) is not None and \
        abs(v.skip_point(imread(os.path.join(story, 'story.png')))[0] - 922) <= 6
    checks['skip popup: story_skip'] = v.screen(imread(os.path.join(story, 'skip_popup.png'))) == 'story_skip'
    # Màn thông tin bàn Episode 3 (26/11): ảnh nền tối, thêm nút Trust Level bên trái 2 nút tròn
    checks['dark stage info: stage'] = v.screen(imread(os.path.join(CALIB, 'live_20261126_ep3', 'stage_dark.png'))) == 'stage'
    # Màn Ready chưa chọn supporter (25/11): không có công tắc AUTO -> vẫn chạy được
    nosup = load('ready_no_supporter.png')
    checks['no supporter: ready'] = v.screen(nosup) == 'ready'
    checks['no supporter: auto_check'] = v.auto_check(nosup) == 'no_supporter'
    checks['with supporter: auto on'] = v.auto_check(ready) == 'on'
    # Popup "Hero Friendship Level Increase" đè lên màn MVP (25/11): phải nhận là 'tap_close', không phải màn MVP
    pop = imread(os.path.join(CALIB, 'live_20261125_popups', 'friendship_level_up.png'))
    checks['friendship popup: tap_close'] = v.screen(pop) == 'tap_close'
    checks['friendship popup: point on text'] = (v.tap_close_point(pop) or (0, 0))[0] in range(540, 605)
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
