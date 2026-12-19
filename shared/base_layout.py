"""Bố cục trên khung chuẩn BASE_W x BASE_H (shared/base_frame.py), dùng chung cho các tool điều khiển game qua giả lập
và ảnh calib nhiều cỡ (Auto Repeat Battle, Auto Labyrinth).

- to_base(): thu ảnh chụp về khung chuẩn: ~16:9 -> 960x540; máy tính bảng (4:3 / 16:10) cắt dải 16:9 ở giữa rồi thu về
  960x540; điện thoại rộng (20:9, 21:9) giữ tỉ lệ với cao 540 (rộng hơn 960).
- layout(): độ dời ngang của 3 nhóm neo trái / giữa / phải trên ảnh đã qua to_base(); shift_reg / shift_pt dời vùng
  tìm và điểm bấm theo nhóm neo của chúng.
- BaseEmuWindow: cửa sổ giả lập (adb_game.AdbGame) chụp ảnh về khung chuẩn và quy đổi điểm bấm trên khung chuẩn ra
  tọa độ máy (_to_device), ngược với to_base().
"""
from __future__ import annotations

import cv2
import numpy as np

from adb_game import AdbError, AdbGame
from base_frame import BASE_H, BASE_W

MAX_CONTENT_W = 1184       # chiều rộng nội dung tối đa của E7 ở chiều cao 540 (~2368x1080); rộng hơn có viền 2 bên
RATIO_TOL = 0.02           # lệch tỉ lệ khung dưới mức này vẫn coi là 16:9


def to_base(img):
    """Thu ảnh về khung chuẩn như khi bot chụp: ~16:9 -> 960x540; máy tính bảng (hẹp hơn 16:9) cắt dải 16:9 ở giữa rồi
    thu về 960x540; điện thoại rộng (>16:9) giữ tỉ lệ với cao 540. Đúng cỡ thì giữ nguyên."""
    h, w = img.shape[:2]
    if w / h < BASE_W / BASE_H - RATIO_TOL:
        band = round(w * BASE_H / BASE_W)
        y0 = (h - band) // 2
        img = img[y0:y0 + band]
        h = band
    size = (round(w * BASE_H / h), BASE_H) if w / h > BASE_W / BASE_H + RATIO_TOL else (BASE_W, BASE_H)
    if (w, h) == size:
        return img
    return cv2.resize(img, size, interpolation=cv2.INTER_AREA if h > BASE_H else cv2.INTER_LINEAR)


def layout(img):
    """Độ dời ngang (dx_l, dx_c, dx_r) của 3 nhóm neo trái / giữa / phải trên ảnh đã qua to_base()."""
    bw = img.shape[1]
    bar = max(0, (bw - MAX_CONTENT_W) // 2)
    return bar, (bw - BASE_W) // 2, (bw - bar) - BASE_W


def shift_reg(region, dx, bw):
    """Dời vùng (x0, y0, x1, y1) ngang dx px, giữ trong [0, bw]."""
    x0, y0, x1, y1 = region
    return max(0, x0 + dx), y0, min(bw, x1 + dx), y1


def shift_pt(point, dx):
    """Dời điểm (x, y) ngang dx px."""
    return point[0] + dx, point[1]


def load_frame(path):
    """Ảnh hiệu chỉnh (ảnh gốc nhiều cỡ, hoặc ảnh cũ đã lưu ở khung 966x543) thu về khung chuẩn; None nếu không đọc được.
    Đọc bằng numpy (cv2.imread không mở được đường dẫn có dấu tiếng Việt)."""
    try:
        img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    except (OSError, ValueError):
        return None
    return None if img is None else to_base(img)


class BaseEmuWindow(AdbGame):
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
        if w / h < BASE_W / BASE_H - RATIO_TOL:
            band = round(w * BASE_H / BASE_W)
            y0 = (h - band) // 2
            return int(round(bx * w / BASE_W)), y0 + int(round(by * band / BASE_H))
        if w / h > BASE_W / BASE_H + RATIO_TOL:
            bw = round(w * BASE_H / h)
            return int(round(bx * w / bw)), int(round(by * h / BASE_H))
        return int(round(bx * w / BASE_W)), int(round(by * h / BASE_H))
