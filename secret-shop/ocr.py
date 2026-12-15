"""Đọc số vàng / Skystone trên thanh tài nguyên.

Hai bộ đọc độc lập:
  1. k-NN trên từng chữ số, mẫu lấy từ ảnh hiệu chỉnh ở nhiều kích thước cửa sổ
     (assets/digits.npz, tạo bởi build_assets.py). Kết quả chỉ được chấp nhận khi
     đúng định dạng nhóm 3 chữ số giữa các dấu phẩy (bắt lỗi dính / mất chữ số).
  2. So khớp ảnh mẫu nguyên chữ số (assets/glyphs.npz): trượt mẫu dọc vùng đọc, không tách ký tự
     bằng ngưỡng sáng như k-NN (17/11: thay cho OCR của Windows - hay trả về rỗng, đọc thiếu, có lúc treo).
Chỉ nhận kết quả khi hai bộ đọc cho cùng một số (nền shop có vệt sáng chạy qua làm k-NN
có lúc đọc sai mà vẫn "chắc chắn"; k-NN hơi phân vân - cách biệt ít nhất AGREE_MARGIN, hoặc bộ đọc 2 rất chắc
chữ số đó (GLYPH_SURE) - vẫn nhận khi bộ đọc 2 đọc ra đúng số đó). Không đọc chắc chắn được thì trả về None; bot sẽ dùng
cách kiểm tra khác.
"""
from __future__ import annotations

import re
import threading

import cv2
import numpy as np

GLYPH = (12, 16)
WHITE_THRESHOLD = 170   # vệt sáng trên nền shop sáng tới ~160, chữ số >200
CUT_THRESHOLD = 120     # chữ số mờ / nén vẫn >120; vệt nền tối <100 không phải chữ số
GLYPH_MIN_SCORE = 0.70  # bộ đọc 2: độ khớp tối thiểu của một chữ số với ảnh mẫu
GLYPH_MARGIN = 0.04     # bộ đọc 2: chữ số tốt nhất phải hơn mọi chữ số khác ở cùng chỗ ít nhất bấy nhiêu
GLYPH_PAD = 1           # lề quanh ảnh mẫu chữ số
NUMBER_RE = re.compile(r'^\d{1,3}(,\d{3})*$')


MAX_GAP = 8          # khoảng trống tối đa giữa 2 ký tự liền nhau của cùng một con số
EDGE = 2             # ký tự sát mép vùng đọc = con số có thể bị cắt cụt
MAX_START = 9        # con số bắt đầu cách mép trái vùng đọc (sát icon) khoảng 4px


def is_digit(w, h, a):
    """Một vùng sáng liền (rộng w, cao h, a điểm ảnh) có cỡ của một chữ số. Dùng chung cho k-NN (segment_ex) và ảnh
    mẫu (glyph_boxes) để hai bên luôn cắt chữ số giống nhau."""
    return 9 <= h <= 20 and w <= 13 and a >= 8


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
        if is_digit(w, h, a):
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


def glyph_boxes(gray):
    """(x, y, w, h) từng chữ số (tách bằng ngưỡng sáng), trái -> phải. Chỉ dùng khi tạo ảnh mẫu."""
    mask = (gray > WHITE_THRESHOLD).astype(np.uint8)
    n, _, st, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    out = [tuple(int(v) for v in st[i][:4]) for i in range(1, n) if is_digit(st[i][2], st[i][3], st[i][4])]
    return sorted(out)


class GlyphReader:
    """Bộ đọc thứ hai: trượt ảnh mẫu nguyên chữ số (ảnh xám, nhiều cỡ cửa sổ) dọc vùng đọc, lấy các chỗ khớp nhất
    không chồng lên nhau. Không tách ký tự bằng ngưỡng sáng như k-NN, nên khi k-NN tách sai (15/11, cửa sổ 960px:
    "171,184,100" đọc thành "17") bộ này vẫn đọc đúng và phủ quyết. Đo 17/11 trên 1,904 lần đọc ở cửa sổ 901-1280px:
    đúng 1,897, không đọc 7, sai 0 (OCR của Windows: sai 56, không đọc 75)."""

    def __init__(self, path):
        data = np.load(path)
        self.templates = []
        off = 0
        for d, (h, w) in zip(data['digits'], data['sizes']):
            self.templates.append((int(d), data['pixels'][off:off + h * w].reshape(h, w).astype(np.float32)))
            off += h * w

    def read(self, img, box):
        """Số đọc được trong `box`, hoặc None."""
        return self.read_ex(img, box)[0]

    def read_ex(self, img, box):
        """(số đọc được, [độ cách biệt của từng chữ số, trái -> phải]) hoặc (None, None). Độ cách biệt = độ khớp của chữ
        số tốt nhất trừ độ khớp của chữ số khác tốt nhất ở cùng chỗ (luôn >= GLYPH_MARGIN khi đọc được)."""
        x0, y0, x1, y1 = box
        raw = img[max(0, y0 - 3):y1 + 3, x0:x1].min(axis=2)
        ink = raw > CUT_THRESHOLD
        nz = np.flatnonzero(ink.any(axis=0))
        if len(nz) == 0:
            return None, None
        end_x = min(raw.shape[1], int(nz[-1]) + 14)
        raw = raw[:, :end_x]
        ink = ink[:, :end_x]
        strip = raw.astype(np.float32)
        H, W = strip.shape
        best = np.full((10, W), -1.0, np.float32)
        width = np.zeros((10, W), np.int32)
        for d, t in self.templates:
            th, tw = t.shape
            if th > H or tw > W:
                continue
            r = cv2.matchTemplate(strip, t, cv2.TM_CCOEFF_NORMED).max(axis=0)
            seg, wseg = best[d, :len(r)], width[d, :len(r)]
            better = r > seg
            seg[better] = r[better]
            wseg[better] = tw
        top = best.max(axis=0)
        taken = []      # (x trái, x phải, chữ số, độ khớp, hơn chữ số khác bao nhiêu)
        for x in np.argsort(-top):
            score = float(top[x])
            if score < GLYPH_MIN_SCORE:
                break
            d = int(best[:, x].argmax())
            w = int(width[d, x])
            if not ink[:, x + 1:max(x + 2, x + w - 1)].any():
                continue
            if any(not (x + w - 2 <= a or x >= b - 2) for a, b, *_ in taken):
                continue
            others = np.delete(best[:, max(0, x - 1):x + 2].max(axis=1), d)
            taken.append((int(x), int(x + w), d, score, score - float(others.max())))
        if not taken:
            return None, None
        taken.sort()
        chain = [taken[0]]                      # chuỗi ký tự liền nhau đầu tiên, bắt đầu sát icon
        for c in taken[1:]:
            if c[0] - chain[-1][1] > MAX_GAP + 2:
                break
            chain.append(c)
        bright = raw > WHITE_THRESHOLD
        # mỗi ký tự phải cao như các chữ số khác: dấu "+" trắng trên icon Skystone nằm sát con số, thấp hơn chữ số, từng
        # bị khớp nhầm thành "1" (17/11, cửa sổ 1024px: "19,844" đọc thành "119,844"). Ký tự thấp ở đầu chuỗi -> bỏ;
        # ở giữa chuỗi -> không đọc.
        ext = []
        for a, b, *_ in chain:
            ys = np.where(bright[:, a + 1:max(a + 2, b - 1)].any(axis=1))[0]
            ext.append((int(ys.min()), int(ys.max())) if len(ys) else (H, -1))
        top, bottom = np.median([e[0] for e in ext]), np.median([e[1] for e in ext])
        tall = [e[0] <= top + 2 and e[1] >= bottom - 2 for e in ext]
        while chain and not tall[0]:
            chain, tall = chain[1:], tall[1:]
        if not chain or not all(tall) or chain[0][0] > MAX_START + 2 or any(c[4] < GLYPH_MARGIN for c in chain):
            return None, None
        # dấu phẩy: điểm sáng ở nửa dưới khe giữa 2 chữ số, nửa trên khe tối
        rows = np.where(np.hstack([bright[:, a + 1:b - 1] for a, b, *_ in chain]).any(axis=1))[0]
        if not len(rows):
            return None, None
        mid = (int(rows.min()) + int(rows.max())) // 2
        text = str(chain[0][2])
        for a, b in zip(chain, chain[1:]):
            gap = bright[:, a[1]:max(a[1], b[0])]
            text += (',' if gap[mid + 2:].sum() >= 2 and gap[:mid].sum() == 0 else '') + str(b[2])
        if not NUMBER_RE.match(text):
            return None, None
        return int(text.replace(',', '')), [c[4] for c in chain]


class NumberReader:
    MIN_MARGIN = 0.02   # khoảng cách tối thiểu giữa chữ số tốt nhất và chữ số khác gần nhất
    # như trên, khi bộ đọc 2 đọc ra đúng cùng số (13/12, BlueStacks tablet 1512x1080 - hình 16:9 rộng 1512px: chữ số "5"
    # của vàng chỉ cách "6" 0.016-0.020, vàng không đọc được ở 5/7 màn hình, bộ đọc 2 đọc đúng cả 7)
    AGREE_MARGIN = 0.01
    # chữ số mà bộ đọc 2 (cùng số) cách chữ số khác ít nhất bấy nhiêu (1.5 lần GLYPH_MARGIN) thì k-NN chỉ cần chọn đúng
    # chữ số đó, không cần cách biệt (13/12, BlueStacks tablet 1512 / 1800x1080: chữ số "5" thứ hai của vàng 205,452,924
    # chỉ cách "6" 0.002-0.009 ở k-NN nên vàng không đọc được sau refresh; bộ đọc 2 đọc "5" cách "6" 0.081-0.105. Đo
    # trên 4,558 lần đọc (ảnh BlueStacks / Steam có số thật, cỡ 900-1920px mỗi 20px): chữ số k-NN dưới AGREE_MARGIN có độ
    # cách biệt ở bộ đọc 2 thấp nhất 0.081, không chữ số nào bộ đọc 2 hay k-NN chọn sai)
    GLYPH_SURE = 0.06

    def __init__(self, samples_path, glyphs_path):
        data = np.load(samples_path)
        self.X = data['X'].astype(np.float32)
        self.Y = data['Y'].astype(np.int64)
        self._same = {int(c): np.flatnonzero(self.Y == c) for c in np.unique(self.Y)}
        self.local = threading.local()   # vùng nhớ tạm cho |X - v|, mỗi luồng một vùng
        self.glyphs = GlyphReader(glyphs_path)

    def distances(self, v):
        """Khoảng cách trung bình |X - v| tới từng mẫu. Ghi vào vùng nhớ dựng sẵn thay vì tạo 2 mảng 2325x192 mới cho
        mỗi chữ số: nhanh hơn ~3 lần, kết quả giống hệt từng bit `np.abs(self.X - v).mean(axis=1)` (cùng phép tính
        float32, cùng thứ tự cộng)."""
        buf = getattr(self.local, 'buf', None)
        if buf is None:
            buf = self.local.buf = np.empty_like(self.X)
        np.subtract(self.X, v, out=buf, casting='no')  # v phải là float32 như X: khác kiểu thì báo lỗi, không lặng lẽ ép
        np.abs(buf, out=buf)
        return buf.mean(axis=1)

    def _read_knn_margins(self, img, box):
        """(giá trị tốt nhất, [margin từng chữ số trái -> phải], extent) hoặc (None, None, None)."""
        tokens, extent = segment_ex(img, box)
        if not tokens:
            return None, None, None
        text, margins = '', []
        for kind, v in tokens:
            if kind == ',':
                text += ','
                continue
            d = self.distances(v)
            i = int(d.argmin())
            best = int(self.Y[i])
            best_d = d[i]
            d[self._same[best]] = np.inf
            margins.append(float(d.min() - best_d))
            text += str(best)
        if not NUMBER_RE.match(text):
            return None, None, None
        return int(text.replace(',', '')), margins, extent

    def read_knn_ex(self, img, box, margin=None):
        """(giá trị tốt nhất, chắc_chắn?, phạm vi x của con số) hoặc (None, False, None).
        chắc_chắn = mọi chữ số đều cách lựa chọn thứ hai ít nhất `margin` (mặc định MIN_MARGIN; danh sách = mức riêng của
        từng chữ số, trái -> phải, khác số chữ số thì không chắc chắn)."""
        margin = self.MIN_MARGIN if margin is None else margin
        value, margins, extent = self._read_knn_margins(img, box)
        if value is None:
            return None, False, None
        if isinstance(margin, list):
            sure = len(margins) == len(margin) and all(g >= n for g, n in zip(margins, margin))
        else:
            sure = all(g >= margin for g in margins)
        return value, sure, extent

    def read(self, img, box, accept=None):
        """Chỉ chấp nhận khi k-NN (chắc chắn) và bộ đọc ảnh mẫu nguyên chữ số cho cùng một số.
        Một bên không đọc được hoặc hai bên khác nhau -> None. Hai bên cùng số mà k-NN chưa chắc chắn: vẫn nhận nếu từng
        chữ số của k-NN cách lựa chọn thứ hai ít nhất AGREE_MARGIN, hoặc chữ số đó ở bộ đọc 2 cách chữ số khác ít nhất
        GLYPH_SURE (hai bên cùng số nên chữ số thứ k của bên này ghép với chữ số thứ k của bên kia).
        `accept`: số dự kiến (sau khi mua / refresh). Bộ đọc 2 không đọc được mà k-NN chắc chắn và đọc đúng khít số này
        -> nhận (k-NN đọc nhầm mà trùng khít số dự kiến gần như không thể); bộ đọc 2 ra số khác thì vẫn phủ quyết."""
        if type(self).read_knn_ex is NumberReader.read_knn_ex and 'read_knn_ex' not in self.__dict__:
            value, margins, _ = self._read_knn_margins(img, box)
            if value is None:
                return None
            sure = all(g >= self.MIN_MARGIN for g in margins)
            other, gaps = self.glyphs.read_ex(img, box)
            if other == value:
                if sure:
                    return value
                if gaps:
                    return value if len(margins) == len(gaps) and all(
                        m >= (0.0 if g >= self.GLYPH_SURE else self.AGREE_MARGIN)
                        for m, g in zip(margins, gaps)) else None
                return value if all(m >= self.AGREE_MARGIN for m in margins) else None
            return value if sure and other is None and accept is not None and value == accept else None
        value, sure, _ = self.read_knn_ex(img, box)
        if value is None:
            return None
        other, gaps = self.glyphs.read_ex(img, box)
        if other == value:
            if sure:
                return value
            need = [0.0 if g >= self.GLYPH_SURE else self.AGREE_MARGIN for g in gaps] if gaps else self.AGREE_MARGIN
            return value if self.read_knn_ex(img, box, need)[1] else None
        return value if sure and other is None and accept is not None and value == accept else None


def build_samples(images_with_truth, widths):
    """Tạo mẫu chữ số: mô phỏng cửa sổ game ở nhiều kích thước rồi chuẩn hóa về khung chuẩn (steam_window.BASE_W x
    BASE_H) giống hệt cách bot chụp màn hình."""
    X, Y = [], []
    for img, values, boxes in images_with_truth:
        for W in widths:
            norm = simulate_width(img, W)
            for box, val in zip(boxes, values):
                digits = [v for kind, v in segment(norm, box) if kind == 'd']
                text = str(val)
                if len(digits) != len(text):
                    continue        # tách lỗi ở kích thước này -> bỏ, không đưa mẫu sai vào
                X.extend(digits)
                Y.extend(int(c) for c in text)
    return np.array(X, dtype=np.float32), np.array(Y, dtype=np.int64)


def simulate_width(img, W):
    """Ảnh khung chuẩn như khi cửa sổ game rộng W px rồi bot chuẩn hóa về khung chuẩn (như build_samples)."""
    if W == img.shape[1]:
        return img
    H = round(W * img.shape[0] / img.shape[1])
    sim = cv2.resize(img, (W, H), interpolation=cv2.INTER_AREA if W < img.shape[1] else cv2.INTER_CUBIC)
    return cv2.resize(sim, (img.shape[1], img.shape[0]),
                      interpolation=cv2.INTER_AREA if W > img.shape[1] else cv2.INTER_LINEAR)


def build_glyphs(images_with_truth, widths):
    """Ảnh mẫu nguyên chữ số cho GlyphReader: cắt từng chữ số (ảnh xám) ở các cỡ cửa sổ `widths` (None = ảnh gốc),
    gom các mẫu cùng chữ số + cùng cỡ thành trung bình. Một mục có thể kèm phần tử thứ 4 là các cỡ riêng của nó (vd
    (None,) cho ảnh chụp gốc đã thu về khung chuẩn). Trả về (digits, sizes, pixels) để lưu vào glyphs.npz."""
    bins = {}
    for img, values, boxes, *own in images_with_truth:
        for W in (own[0] if own else widths):
            norm = img if W is None else simulate_width(img, W)
            for box, val in zip(boxes, values):
                if box is None or val is None:
                    continue
                x0, y0, x1, y1 = box
                gray = norm[y0:y1, x0:x1].min(axis=2).astype(np.float32)
                gb = glyph_boxes(gray)
                text = str(val)
                if len(gb) < len(text) or gb[0][0] > MAX_START:
                    continue        # tách lỗi ở kích thước này -> bỏ, không đưa mẫu sai vào
                for (x, y, w, h), ch in zip(gb, text):
                    patch = gray[max(0, y - GLYPH_PAD):y + h + GLYPH_PAD, max(0, x - GLYPH_PAD):x + w + GLYPH_PAD]
                    bins.setdefault((int(ch), patch.shape), []).append(patch)
    keys = sorted(bins)
    digits = np.array([d for d, _ in keys], np.int64)
    sizes = np.array([shape for _, shape in keys], np.int64)
    pixels = np.concatenate([np.mean(bins[k], axis=0).ravel() for k in keys]).astype(np.float32)
    return digits, sizes, pixels
