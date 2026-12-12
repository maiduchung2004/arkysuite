"""Phần chung của các bài test Idle Forge. Nhập module này TRƯỚC app / forge:

- dữ liệu tạm: settings.json, logs/, history.csv, diag/ và %LOCALAPPDATA% nằm trong một thư mục tạm, tự xoá khi thoát
  (atexit), không lẫn vào dữ liệu thật của người dùng;
- không bao giờ tìm, chụp hay bấm vào cửa sổ game thật: GameWindow.find luôn False, còn _post / capture /
  capture_client của shared/steam_window.GameWindow bị thay bằng hàm báo lỗi (chặn trước khi nhập forge);
- chặn adb thật như Auto Repeat Battle (tool chưa dùng adb, giữ sẵn để khi port sang giả lập không quên);
- khung hình tổng hợp (synthetic) dựng từ ảnh mẫu đã commit trong assets/, dùng được cả khi không có calib/;
- setup_app() / open_app(): nhập app.py với phím tắt giả, âm báo giả, không nháy taskbar, không gọi người dùng
  (attention), ghi lại vào SOUNDS / FLASHES / ATTENTION (cho các bài test giao diện);
  report(): in OK / FAIL từng dòng.
Thư mục tests/ ở gốc repo cũng vào sys.path: `from fakes import FakeHub, sandbox_report`."""
import atexit
import json
import os
import shutil
import sys
import tempfile

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.dirname(HERE)
sys.path.insert(0, TOOL)
REPO_TESTS = os.path.join(os.path.dirname(TOOL), 'tests')
if REPO_TESTS not in sys.path:
    sys.path.append(REPO_TESTS)
sys.stdout.reconfigure(encoding='utf-8')

TMP = tempfile.mkdtemp(prefix='if_test_')
atexit.register(shutil.rmtree, TMP, ignore_errors=True)
os.environ['LOCALAPPDATA'] = os.path.join(TMP, 'localappdata')
DATA = os.path.join(TMP, 'data')
LOGS = os.path.join(DATA, 'logs')
SETTINGS = os.path.join(TMP, 'settings.json')

import i18n  # noqa: E402,F401  (thêm shared/ vào sys.path)
import steam_window  # noqa: E402


def _blocked(*_a, **_k):
    raise AssertionError('tests never touch the real game window')


# Chốt chặn đặt trước khi nhập forge: không cú bấm / cuộn / chụp nào tới được cửa sổ thật
steam_window.GameWindow._post = _blocked
steam_window.GameWindow.capture = _blocked
steam_window.GameWindow.capture_client = _blocked
steam_window.GameWindow.find = lambda self: False

import forge  # noqa: E402
import adb_game  # noqa: E402

forge.SETTINGS, forge.LOGS = SETTINGS, LOGS
forge.HISTORY = os.path.join(LOGS, 'history.csv')
forge.DIAG = os.path.join(LOGS, 'diag')
forge.GameWindow.find = lambda self: False


def _no_adb_server(serial, service, timeout=10.0):
    raise adb_game.AdbServerDown('tests never talk to the real adb server')


adb_game.adb_open = _no_adb_server
adb_game.listening_pids = lambda: {}
adb_game.port_open = lambda serial, timeout=0.1: False
adb_game.detect_emulators = lambda processes=None: []
SOUNDS = []
FLASHES = []            # hwnd mỗi lần nháy taskbar (flash_taskbar giả)
ATTENTION = []          # (hwnd, sound) mỗi lần gọi người dùng (attention giả: không nháy, không phát âm thật)

CALIB = os.path.join(TOOL, 'calib')
HAVE_CALIB = (os.path.isdir(os.path.join(CALIB, 'rec1')) and os.path.isdir(os.path.join(CALIB, 'user'))
              and not os.environ.get('IF_TEST_NO_CALIB'))       # đặt biến này để thử như máy không có calib/


def calib_frame(name):
    """Ảnh calib: 'u01' (calib/user/u01.png) hoặc số khung của calib/rec1 (vd. 13); None nếu không có."""
    import glob
    if isinstance(name, str) and name.startswith('u'):
        path = os.path.join(CALIB, 'user', name + '.png')
    else:
        found = glob.glob(os.path.join(CALIB, 'rec1', f'{int(name):04d}_*.png'))
        path = found[0] if found else ''
    img = forge.imread(path) if path and os.path.exists(path) else None
    if img is not None and img.shape[:2] != (forge.BASE_H, forge.BASE_W):
        img = cv2.resize(img, (forge.BASE_W, forge.BASE_H), interpolation=cv2.INTER_AREA)
    return img


# ================================================================== Khung hình tổng hợp từ assets/
_T = {}


def tmpl(name):
    if name not in _T:
        _T[name] = forge.imread(os.path.join(forge.ASSETS, f'{name}.png'))
    return _T[name]


def paste(img, name, x, y):
    t = tmpl(name)
    h, w = t.shape[:2]
    img[y:y + h, x:x + w] = t


def background(seed=1):
    """Nền tối có vân (giống tường lò rèn), cố định theo seed."""
    rng = np.random.default_rng(seed)
    noise = rng.integers(0, 255, (forge.BASE_H // 8 + 1, forge.BASE_W // 8 + 1, 3), dtype=np.uint8)
    img = cv2.resize(noise, (forge.BASE_W, forge.BASE_H), interpolation=cv2.INTER_CUBIC)
    return (img.astype(np.float32) * 0.35 + np.array([30, 45, 60], np.float32)).clip(0, 255).astype(np.uint8)


ORANGE = (60, 140, 250)          # BGR mũi tên cam / lửa
GREEN_DOT = (70, 200, 100)
DARK_DOT = (30, 35, 45)


CREAM = (170, 225, 250)          # BGR viền sáng kem / vàng quanh thẻ Mission nhận được thưởng
REQUEST_ORANGE = (42, 96, 208)   # BGR chấm cam trên nút Request (đo trên ảnh điện thoại)
CARD_DOT_ORANGE = (13, 87, 221)  # BGR chấm cam trên thẻ Request đã xong (popup)
REQUEST_TAB_OFF = (233, 243, 247)  # BGR nền be của tab không được chọn trong popup Request (đo 12/12)
REQUEST_DOT_AT = (28, 404)       # tâm chấm trên nút Request (PC 966)
STAMINA_LOW = 0.18               # vòng thể lực còn ~18%: ~110 điểm xanh (giữa mức mệt cũ 40 và STAMINA_MIN 150)


def mission_card(img, mission=0, glow=False):
    """Thẻ Mission góc trên phải: hình riêng cho mỗi nhiệm vụ (mã `mission`); glow: dải trên của viền sáng kem."""
    x0, y0, x1, y1 = forge.MISSION_CARD
    rng = np.random.default_rng(500 + mission)
    art = rng.integers(40, 220, (3, 8, 3), dtype=np.uint8)
    img[y0:y1, x0:x1] = cv2.resize(art, (x1 - x0, y1 - y0), interpolation=cv2.INTER_NEAREST)
    if glow:
        (ox0, oy0, ox1, _), (_, iy0, _, _) = forge.MISSION_RING
        img[oy0:iy0, ox0:ox1] = CREAM


_GLYPHS = {}


def glyph(ch):
    """Mẫu độ đậm (float32, cao DIGIT_ROWS) của ký tự `ch` lấy từ assets/storage_digits.png (ô đầu tiên của hàng),
    cắt đúng đoạn cột của chính ký tự đó (ô 11 px có thể dính mép ký tự bên cạnh) + 1 cột mờ mỗi bên."""
    if ch not in _GLYPHS:
        sheet = forge.imread(os.path.join(forge.ASSETS, 'storage_digits.png'))[..., 1].astype(np.float32)
        h = forge.DIGIT_ROWS[1] - forge.DIGIT_ROWS[0]
        i = forge.DIGIT_CHARS.index(ch)
        cell = sheet[i * h:(i + 1) * h, :forge.DIGIT_W]
        a, b = next((a, b) for a, b in forge.digit_spans(cell) if a <= forge.DIGIT_W // 2 < b)
        out = cell[:, max(0, a - 1):min(forge.DIGIT_W, b + 1)].copy()
        out[:, :a - max(0, a - 1)] = np.minimum(out[:, :a - max(0, a - 1)], 40)
        if b < forge.DIGIT_W:
            out[:, -1] = np.minimum(out[:, -1], 40)
        _GLYPHS[ch] = out
    return _GLYPHS[ch]


def draw_count(img, text):
    """Dòng số đồ "N/cap" trên ô kho (nền sáng, chữ xám đậm), dựng từ mẫu chữ số thật; text=None: số bị che (số bay
    lên đè: không đọc được)."""
    x0, y0, x1, y1 = forge.STORAGE_COUNT_REGION
    img[y0:y1, x0:x1] = 235
    if text is None:
        img[y0 + 2:y1 - 2, x0 + 2:x1 - 2] = (40, 60, 200)     # số bay lên màu đỏ phủ kín dòng số
        return img
    ink = np.zeros((y1 - y0, x1 - x0), np.float32)
    x = 4
    for ch in text:
        g = glyph(ch)
        ink[forge.DIGIT_ROWS[0]:forge.DIGIT_ROWS[1], x:x + g.shape[1]] = g
        x += g.shape[1] + 1
    img[y0:y1, x0:x1] = np.clip(235 - ink, 0, 255).astype(np.uint8)[..., None]
    return img


def request_dot(img, at=REQUEST_DOT_AT):
    """Chấm cam tròn (~50 điểm) trên nút Request: có thẻ Request đã xong để nhận."""
    cv2.circle(img, at, 4, REQUEST_ORANGE, -1)
    return img


def n_badge(img, at=(22, 404)):
    """Huy hiệu "N" cam có chữ N trắng (như u01) trên nút Request: không phải chấm có thưởng."""
    cv2.circle(img, at, 7, REQUEST_ORANGE, -1)
    x, y = at
    img[y - 4:y + 4, x - 3:x - 1] = 255
    img[y - 4:y + 4, x + 1:x + 3] = 255
    img[y - 2:y + 1, x - 1:x + 1] = 255
    return img


def main_frame(full=False, fever='0', badge=True, dots=3, seed=1, tired=False, stamina=None, mission=0, glow=False,
               run=False, count=False, request=False):
    """Màn Rèn: fever '0' (chưa đủ), '100' (đủ, chưa bật), 'active' (đang Fever), 'locked'. stamina: phần vòng thể lực
    còn lại (0-1, None = đầy; tired=True = cạn). mission / glow: thẻ Mission (mission_card). run=True: màn đang đánh
    Challenge (không có nhãn Crafting Info, nút Retry tròn góc dưới trái). count: dòng "N/cap" trên ô kho (draw_count;
    None = bị che); False (mặc định): không vẽ, ảnh giữ nguyên như trước. request=True: chấm cam trên nút Request."""
    img = background(seed)
    paste(img, 'title', 45, 12)
    if run:
        paste(img, 'retry_button', 62, 462)
    else:
        paste(img, 'crafting_label', 235, 467)
    mission_card(img, mission, glow)
    if full:
        paste(img, 'full_badge', 665, 430)
    if fever in ('100', 'active'):
        paste(img, 'fever_100', 748, 490)
    if fever == 'active':
        y0, y1 = forge.FEVER_GLOW_ROWS
        img[y0:y1, :] = ORANGE
    if badge:
        pts = np.array([[63, 290], [74, 303], [68, 303], [68, 320], [58, 320], [58, 303], [52, 303]], np.int32)
        cv2.fillPoly(img, [pts], ORANGE)
    x0, y0, x1, y1 = forge.STAMINA_REGION
    img[y0:y1, x0:x1] = (60, 60, 60)                    # nền chân dung (không xanh)
    if not tired:                                       # vòng thể lực xanh (đầy hoặc còn một phần)
        cv2.ellipse(img, ((x0 + x1) // 2, (y0 + y1) // 2), (38, 38), -90, 0, 360 * (1 if stamina is None else stamina),
                    (230, 200, 60), 2)           # vòng đầy ~620 điểm xanh như ảnh thật (PC 622, điện thoại 636)
    for i, (x, y) in enumerate(forge.CHALLENGE_DOTS):
        cv2.circle(img, (x, y), 7, GREEN_DOT if i < dots else DARK_DOT, -1)
    if count is not False:
        draw_count(img, count)
    if request:
        request_dot(img)
    return img


def dim(img, k=0.3):
    return (img.astype(np.float32) * k).astype(np.uint8)


def popup_frame(kind, under=None, lit=None, tap_close=True, request_dots=()):
    """Popup trên màn Rèn phủ tối: 'storage', 'challenge' (lit: True sáng / False xám / 'mid' lưng chừng),
    'challenge_failed' / 'challenge_success' (popup kết quả Challenge),
    'levelup', 'crafting', 'request' (request_dots: hoành độ chấm cam của các thẻ Daily Delivery đã xong), 'unknown'
    (popup không có tiêu đề đã biết)."""
    img = dim(main_frame() if under is None else under)
    img[60:500, 180:790] = (238, 242, 245)
    if kind == 'storage':
        paste(img, 'storage_title', 445, 65)
        img[446:492, 378:588] = (54, 70, 90)
        paste(img, 'sell_all', 445, 455)
    elif kind == 'challenge':
        paste(img, 'challenge_title', 415, 114)
        if lit is True:
            img[452:500, 400:566] = (54, 70, 92)
            cv2.putText(img, 'Challenge', (430, 486), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (255, 255, 255), 2)
        elif lit == 'mid':
            img[452:500, 400:566] = (140, 150, 160)
            cv2.putText(img, 'Challenge', (430, 486), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (250, 250, 250), 2)
        else:
            img[452:500, 400:566] = (196, 198, 200)
            cv2.putText(img, 'Challenge', (430, 486), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (222, 222, 222), 2)
    elif kind == 'levelup':
        img[100:136, 360:610] = (60, 75, 95)
        paste(img, 'levelup_title', 410, 103)
    elif kind == 'crafting':
        paste(img, 'crafting_title', 440, 114)
    elif kind == 'request':
        paste(img, 'request_tab', 335, 78)
        img[72:105, 488:676] = REQUEST_TAB_OFF      # tab Special Delivery không được chọn: nền be
        for x in request_dots:
            cv2.circle(img, (x, 337), 4, CARD_DOT_ORANGE, -1)
    elif kind == 'challenge_failed':                    # "Promotion Challenge Failed": Back (trái) và Retry (phải)
        paste(img, 'failed_title', 588, 138)
        img[372:412, 395:485] = (54, 70, 92)
        img[372:412, 500:565] = (54, 70, 92)
    elif kind == 'challenge_success':                   # "Promotion Challenge Success": Confirm
        paste(img, 'success_title', 580, 138)
        img[372:408, 425:541] = (54, 70, 92)
    if tap_close:
        img[505:543, 380:590] = 0
        paste(img, 'tap_close', 437, 513)
    return img


CARD_X0, CARD_PITCH = 105, 170


def upgrade_frame(cards, under=None):
    """Bảng Upgrade mở: cards = [(mã thẻ, mua được?[, cấp])] trái sang phải (tối đa 6, thẻ thứ 6 bị cắt mép phải)."""
    img = (main_frame() if under is None else under).copy()
    img[195:543, :] = (236, 240, 244)
    paste(img, 'upgrade_header', 440, 205)
    for i, card in enumerate(cards[:6]):
        cid, buyable, level = (tuple(card) + (0,))[:3]
        cx = CARD_X0 + CARD_PITCH * i
        x0, x1 = max(0, cx - 72), min(forge.BASE_W, cx + 72)
        if x0 >= x1:
            continue
        rng = np.random.default_rng(100 + cid * 50 + level)         # mỗi thẻ (và mỗi cấp) một hình riêng
        art = rng.integers(40, 220, (6, 6, 3), dtype=np.uint8)
        art = cv2.resize(art, (144, 150), interpolation=cv2.INTER_NEAREST)
        img[290:440, x0:x1] = art[:, x0 - (cx - 72):x1 - (cx - 72)]
        img[458:488, x0:min(forge.BASE_W, cx + 62)] = (55, 62, 70)
        if buyable and cx + 46 + 11 <= forge.BASE_W:
            paste(img, 'price_arrow', cx + 46 - 11, 450)
    return img


def connection_frame():
    img = dim(main_frame())
    img[153:159, :] = 200
    img[384:390, :] = 200
    img[159:384, :] = (90, 40, 20)
    return img


def setup_app():
    """app.py với dữ liệu tạm, phím tắt giả, âm báo giả, không nháy nút trên thanh tác vụ, không gọi người dùng."""
    import app
    app.LOGS, app.DATA = LOGS, DATA
    app.Hotkey = lambda name, callback: None
    app.play_sound = SOUNDS.append
    app.flash_taskbar = lambda hwnd, *a, **k: FLASHES.append(hwnd)
    app.attention = lambda hwnd, sound=True: ATTENTION.append((hwnd, sound))
    return app


def open_app(settings=None, scaling=None, report_errors=False, hotkey=None):
    """Mở tool như main() trong một cửa sổ gần như trong suốt (như tests/_common.py của Auto Repeat Battle)."""
    import tkinter as tk
    app = setup_app()
    if hotkey is not None:
        app.Hotkey = hotkey
    if settings is not None:
        with open(SETTINGS, 'w', encoding='utf-8') as f:
            json.dump(settings, f)
    root = tk.Tk()
    if scaling:
        root.tk.call('tk', 'scaling', scaling)
    root.attributes('-alpha', 0.01)
    if report_errors:
        root.report_callback_exception = app.report_error
    a = app.App(root)
    root.update()
    return a


def report(results):
    """In từng kiểm tra (tên, đạt, chi tiết); True khi có kiểm tra và tất cả đều đạt."""
    for name, ok, detail in results:
        print(f'{"OK  " if ok else "FAIL"} {name}  ({detail})')
    return bool(results) and all(ok for _, ok, _ in results)
