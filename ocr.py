"""Đọc số vàng / Skystone trên thanh tài nguyên.

Hai bộ đọc độc lập:
  1. k-NN trên từng chữ số, mẫu lấy từ ảnh hiệu chỉnh ở nhiều kích thước cửa sổ
     (assets/digits.npz, tạo bởi build_assets.py). Kết quả chỉ được chấp nhận khi
     đúng định dạng nhóm 3 chữ số giữa các dấu phẩy (bắt lỗi dính / mất chữ số).
  2. OCR có sẵn của Windows (winrt).
Chỉ nhận kết quả khi hai bộ đọc cho cùng một số (nền shop có vệt sáng chạy qua làm k-NN
có lúc đọc sai mà vẫn "chắc chắn"). Không đọc chắc chắn được thì trả về None; bot sẽ dùng
cách kiểm tra khác.
"""
from __future__ import annotations

import re

import cv2
import numpy as np

GLYPH = (12, 16)
WHITE_THRESHOLD = 170   # vệt sáng trên nền shop sáng tới ~160, chữ số >200
OCR_FLOOR = 130         # Windows OCR: xóa nền tối hơn mức này trước khi đọc (150 làm mất nét, không đọc được)
OCR_SCALE = 2
NUMBER_RE = re.compile(r'^\d{1,3}(,\d{3})*$')


MAX_GAP = 8          # khoảng trống tối đa giữa 2 ký tự liền nhau của cùng một con số
EDGE = 2             # ký tự sát mép vùng đọc = con số có thể bị cắt cụt
MAX_START = 9        # con số bắt đầu cách mép trái vùng đọc (sát icon) khoảng 4px


def segment_ex(img, box):
    """Tách con số đầu tiên (tính từ trái) trong vùng `box`.
    Trả về (tokens, (x_trái, x_phải) theo tọa độ ảnh) hoặc ([], None) nếu không chắc chắn.
    token: ('d', vector) hoặc (',', None)."""
    x0, y0, x1, y1 = box
    gray = img[y0:y1, x0:x1].min(axis=2)          # chữ trắng: cả 3 kênh đều sáng
    mask = (gray > WHITE_THRESHOLD).astype(np.uint8)
    n, _, st, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    digits, small = [], []
    for i in range(1, n):
        x, y, w, h, a = (int(v) for v in st[i])
        if 9 <= h <= 20 and w <= 13 and a >= 8:
            g = gray[y:y + h, x:x + w].astype(np.float32)
            g = (g - g.min()) / max(1.0, float(g.max() - g.min()))
            digits.append((x, w, y, h, cv2.resize(g, GLYPH, interpolation=cv2.INTER_AREA).ravel()))
        elif h <= 8 and w <= 6 and a >= 2:
            small.append((x, w, y, h))
    if not digits:
        return [], None
    top = float(np.median([d[2] for d in digits]))
    bottom = float(np.median([d[2] + d[3] for d in digits]))
    mid = (top + bottom) / 2
    tokens = [(x, x + w, 'd', v) for x, w, _, _, v in digits]
    for x, w, y, h in small:   # dấu phẩy: nằm ở nửa dưới, chạm hoặc thấp hơn chân chữ số
        if y >= mid and y + h >= bottom - 2:
            tokens.append((x, x + w, ',', None))
    tokens.sort(key=lambda t: t[0])
    # Chỉ lấy chuỗi ký tự liền nhau đầu tiên (bỏ icon / số khác nằm phía sau)
    chain = [tokens[0]]
    for t in tokens[1:]:
        gap = t[0] - chain[-1][1]
        if gap > MAX_GAP:
            if t[2] == 'd' and gap <= 2 * MAX_GAP:
                return [], None                   # chữ số rời ra hơi xa: có thể bị tách đôi con số
            break
        chain.append(t)
    if chain[0][2] != 'd' or chain[-1][2] != 'd':
        return [], None
    if chain[0][0] < EDGE or chain[-1][1] > (x1 - x0) - EDGE:
        return [], None                           # chạm mép -> có thể bị cắt cụt
    if chain[0][0] > MAX_START:
        return [], None                           # số luôn bắt đầu sát icon; xa hơn = mất chữ số đầu
    return [(kind, v) for _, _, kind, v in chain], (x0 + chain[0][0], x0 + chain[-1][1])


def segment(img, box):
    return segment_ex(img, box)[0]


class WinOcr:
    """OCR của Windows (Windows.Media.Ocr). Không có thì available = False.
    Ưu tiên gói OCR tiếng Anh; máy không có thì dùng gói OCR của ngôn ngữ Windows đang dùng
    (chỉ cần đọc chữ số nên ngôn ngữ nào cũng được)."""

    def __init__(self):
        self.available = False
        self.language = None
        try:
            import asyncio
            from winrt.windows.globalization import Language
            from winrt.windows.graphics.imaging import BitmapAlphaMode, BitmapPixelFormat, SoftwareBitmap
            from winrt.windows.media.ocr import OcrEngine
            from winrt.windows.storage.streams import DataWriter
            self._engine = OcrEngine.try_create_from_language(Language('en-US'))
            if self._engine is None:
                self._engine = OcrEngine.try_create_from_user_profile_languages()
            if self._engine is not None:
                self.language = self._engine.recognizer_language.language_tag
            self._asyncio = asyncio
            self._SB, self._fmt, self._alpha, self._DW = SoftwareBitmap, BitmapPixelFormat, BitmapAlphaMode, DataWriter
            self.available = self._engine is not None
        except Exception:
            pass

    def read(self, img, box):
        if not self.available:
            return None
        try:
            x0, y0, x1, y1 = box
            g = img[max(0, y0 - 4):y1 + 4, max(0, x0):x1].min(axis=2).astype(np.float32)
            g = np.clip((g - OCR_FLOOR) * 255.0 / (255 - OCR_FLOOR), 0, 255).astype(np.uint8)
            g = 255 - cv2.resize(g, None, fx=OCR_SCALE, fy=OCR_SCALE, interpolation=cv2.INTER_CUBIC)
            g = cv2.copyMakeBorder(g, 30, 30, 30, 30, cv2.BORDER_CONSTANT, value=255)
            bgra = cv2.cvtColor(g, cv2.COLOR_GRAY2BGRA)
            dw = self._DW()
            dw.write_bytes(bgra.tobytes())
            sb = self._SB.create_copy_from_buffer(dw.detach_buffer(), self._fmt.BGRA8,
                                                  bgra.shape[1], bgra.shape[0], self._alpha.PREMULTIPLIED)

            async def rec():
                return await self._engine.recognize_async(sb)

            text = self._asyncio.run(rec()).text.replace(' ', '').replace('.', ',')
            m = re.search(r'\d{1,3}(,\d{3})+|\d+', text)
            return int(m.group(0).replace(',', '')) if m else None
        except Exception:
            return None


class NumberReader:
    MIN_MARGIN = 0.02   # khoảng cách tối thiểu giữa chữ số tốt nhất và chữ số khác gần nhất

    def __init__(self, samples_path, use_winocr=True):
        data = np.load(samples_path)
        self.X = data['X'].astype(np.float32)
        self.Y = data['Y'].astype(np.int64)
        self.win = WinOcr() if use_winocr else None

    def read_knn_ex(self, img, box):
        """(giá trị tốt nhất, chắc_chắn?, phạm vi x của con số) hoặc (None, False, None).
        chắc_chắn = mọi chữ số đều cách lựa chọn thứ hai ít nhất MIN_MARGIN."""
        tokens, extent = segment_ex(img, box)
        if not tokens:
            return None, False, None
        text = ''
        sure = True
        for kind, v in tokens:
            if kind == ',':
                text += ','
                continue
            d = np.abs(self.X - v).mean(axis=1)
            i = int(d.argmin())
            best = int(self.Y[i])
            if d[self.Y != best].min() - d[i] < self.MIN_MARGIN:
                sure = False
            text += str(best)
        if not NUMBER_RE.match(text):
            return None, False, None
        return int(text.replace(',', '')), sure, extent

    def read_knn(self, img, box):
        value, sure, _ = self.read_knn_ex(img, box)
        return value if sure else None

    def read(self, img, box):
        """Chỉ chấp nhận khi k-NN (chắc chắn) và Windows OCR cho cùng một số.
        Một bên không đọc được hoặc hai bên khác nhau -> None."""
        value, sure, extent = self.read_knn_ex(img, box)
        if value is None or not sure or self.win is None:
            return None
        # Windows OCR chỉ đọc đúng phần con số k-NN đã tách (cộng lề nhỏ)
        # (từ đầu vùng đọc tới quá cuối con số một chút, để nếu k-NN làm rơi mất
        #  một nhóm chữ số thì Windows OCR vẫn thấy và phủ quyết)
        other = self.win.read(img, (box[0], box[1], min(box[2], extent[1] + 2 * MAX_GAP), box[3]))
        return value if other == value else None


def build_samples(images_with_truth, widths):
    """Tạo mẫu chữ số: mô phỏng cửa sổ game ở nhiều kích thước rồi chuẩn hóa về 966x543
    giống hệt cách bot chụp màn hình."""
    X, Y = [], []
    for img, values, boxes in images_with_truth:
        for W in widths:
            if W == img.shape[1]:
                norm = img
            else:
                H = round(W * img.shape[0] / img.shape[1])
                sim = cv2.resize(img, (W, H), interpolation=cv2.INTER_AREA if W < img.shape[1] else cv2.INTER_CUBIC)
                norm = cv2.resize(sim, (img.shape[1], img.shape[0]),
                                  interpolation=cv2.INTER_AREA if W > img.shape[1] else cv2.INTER_LINEAR)
            for box, val in zip(boxes, values):
                digits = [v for kind, v in segment(norm, box) if kind == 'd']
                text = str(val)
                if len(digits) != len(text):
                    continue        # tách lỗi ở kích thước này -> bỏ, không đưa mẫu sai vào
                X.extend(digits)
                Y.extend(int(c) for c in text)
    return np.array(X, dtype=np.float32), np.array(Y, dtype=np.int64)
