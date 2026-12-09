"""Đọc màn hình draft World Arena từ một ảnh vùng hiển thị (client) của cửa sổ game.

Chỉ đọc ảnh, không đụng vào game. Toạ độ đo trên khung 2000x1070 (game tiếng Anh, bản Steam); game co giãn theo
CHIỀU CAO, thẻ bên mình neo mép trái, thẻ đối thủ neo mép phải, phần giữa neo tâm. Cửa sổ phải rộng từ 16:9 trở lên.
"""
import os

import cv2
import numpy as np

import art

HERE = os.path.dirname(os.path.abspath(__file__))
LABEL_DIR = os.path.join(HERE, 'assets', 'labels')

REF_W, REF_H = 2000, 1070
S = 0.4                                   # mọi phép so làm ở 40 % khung đo (cao 428 px)
CANON_H = round(REF_H * S)

CARD_TOP = (180, 328, 477, 625, 774)      # mép trên 5 thẻ
ART_H, ART_LEFT, ART_RIGHT = 126, 27, 1550    # ảnh dọc: cao 126; bên mình lật gương, sát x=27; đối thủ sát x=1550
GUARD = 2                                 # thẻ thứ 3 (Ban Protection): khiên và sao che bớt mặt nên vùng so nhỏ hơn
# vùng so trên thẻ: x0, x1 tuyệt đối; y0, y1 tính từ mép trên thẻ
PATCH = {('me', False): (60, 190, 14, 90), ('me', True): (100, 188, 11, 79),
         ('opp', False): (1390, 1520, 14, 90), ('opp', True): (1372, 1474, 11, 79)}
PREBAN_X, PREBAN_Y = (649, 732, 842, 925), 1008    # tâm 4 icon Pre-Ban: 2 của mình, 2 của đối thủ
PREBAN_D, PREBAN_R = 75, 27               # đường kính icon game vẽ ra, bán kính vùng so (bỏ viền vàng)
LABEL_BOX = (660, 915, 30, 84)            # chữ trên đồng hồ: Your Turn / Opponent's Turn / BAN / Ready
LABELS = ('my_turn', 'opp_turn', 'ban', 'ready')

HERO_MIN, HERO_GAP = 0.80, 0.05           # điểm tối thiểu, khoảng cách tối thiểu với tướng đứng nhì
PREBAN_MIN, PREBAN_GAP = 0.80, 0.08
DIM_MIN = 0.50                            # điểm tối thiểu với tướng đã biết để coi là thẻ của nó bị tối đi
LABEL_MIN = 0.75
GAIN_LOCKED, GAIN_HELD = 0.76, 0.36       # độ sáng so với ảnh gốc: đã chốt ~0.9, đang rê chuột ~0.46, bị ban ~0.3


class Matcher:
    """So một mảnh ảnh với mọi ảnh mẫu bằng tương quan chuẩn hoá có mặt nạ (bỏ phần trong suốt của ảnh mẫu)."""

    def __init__(self, codes, patches, masks, reach):
        self.codes = np.array(codes)
        self.size = patches[0].shape[1], patches[0].shape[0]
        self.reach = reach
        m = np.repeat(np.stack(masks)[..., None], 3, axis=3).reshape(len(codes), -1).astype(np.float32)
        t = np.stack(patches).reshape(len(codes), -1).astype(np.float32)
        self.n = m.sum(1)
        t = (t - ((t * m).sum(1) / self.n)[:, None]) * m
        self.mask, self.tmpl, self.norm2 = m, t, (t * t).sum(1)

    def match(self, canon, cx, cy, known=None):
        """Tướng khớp nhất quanh tâm (cx, cy): (code, score, gap, gain, (score, gain) của tướng `known` hoặc None)."""
        q = []
        for dy in range(-self.reach, self.reach + 1):
            for dx in range(-self.reach, self.reach + 1):
                q.append(cv2.getRectSubPix(canon, self.size, (cx + dx, cy + dy)).reshape(-1))
        q = np.stack(q, axis=1).astype(np.float32)
        num = self.tmpl @ q
        m = self.mask @ np.hstack([q, q * q])          # một phép nhân cho cả tổng và tổng bình phương
        mq, mqq = m[:, :q.shape[1]], m[:, q.shape[1]:]
        var = mqq - mq ** 2 / self.n[:, None]
        score = num / np.sqrt(self.norm2[:, None] * np.maximum(var, self.n[:, None]))   # sàn: độ lệch chuẩn 1
        shift = score.argmax(1)
        rows = np.arange(len(shift))
        best = score[rows, shift]
        i = int(best.argmax())
        others = best[self.codes != self.codes[i]]
        gain = lambda j: float(num[j, shift[j]] / self.norm2[j])
        same = np.flatnonzero(self.codes == known)
        k = same[best[same].argmax()] if len(same) else None
        return (str(self.codes[i]), float(best[i]), float(best[i] - others.max()), gain(i),
                None if k is None else (float(best[k]), gain(k)))


def _warp(img, scale, x0, y0, w, h):
    """Cắt vùng w x h bắt đầu tại (x0, y0) của ảnh đã nhân tỉ lệ `scale`; trả về BGR và mặt nạ phần không trong suốt."""
    a = img[..., 3:].astype(np.float32) / 255
    pre = np.dstack([img[..., :3].astype(np.float32) * a, a])
    if scale < 1:
        pre = cv2.GaussianBlur(pre, (0, 0), 0.45 * np.sqrt(1 / scale ** 2 - 1) + 1e-3)
    m = np.float32([[scale, 0, -x0 + (scale - 1) / 2], [0, scale, -y0 + (scale - 1) / 2]])
    out = cv2.warpAffine(pre, m, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    alpha = out[..., 3]
    return out[..., :3] / np.maximum(alpha, 1e-3)[..., None], alpha > 0.9


class DraftVision:
    def __init__(self):
        self.names = art.hero_names()
        wide, rnd = art.load_kind('wide'), art.load_kind('round')
        if not wide or not rnd:
            raise RuntimeError('No hero pictures. Run: python art.py')
        self.cards = {key: self._card_matcher(wide, *key) for key in PATCH}
        self.prebans = self._preban_matcher(rnd)
        self.labels = {}
        for name in LABELS:
            path = os.path.join(LABEL_DIR, name + '.png')
            if os.path.exists(path):
                self.labels[name] = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_GRAYSCALE)

    # ------------------------------------------------------------ dựng mẫu
    @staticmethod
    def _card_matcher(wide, side, guard):
        x0, x1, y0, y1 = PATCH[side, guard]
        w, h = round((x1 - x0) * S), round((y1 - y0) * S)
        codes, patches, masks = [], [], []
        for code, img in wide:
            scale = ART_H * S / img.shape[0]
            if side == 'me':
                img, left = img[:, ::-1], ART_LEFT * S
            else:
                left = ART_RIGHT * S - img.shape[1] * scale
            p, m = _warp(img, scale, x0 * S - left, y0 * S, w, h)
            if m.mean() < 0.25:           # gần như không có hình trong vùng so
                continue
            codes.append(code)
            patches.append(p)
            masks.append(m)
        return Matcher(codes, patches, masks, reach=2)

    @staticmethod
    def _preban_matcher(rnd):
        side = round(2 * PREBAN_R * S) | 1
        c = side // 2
        yy, xx = np.mgrid[:side, :side]
        disc = (xx - c) ** 2 + (yy - c) ** 2 <= (PREBAN_R * S) ** 2
        codes, patches, masks = [], [], []
        for code, img in rnd:
            scale = PREBAN_D * S / img.shape[0]
            off = PREBAN_D * S / 2 - c - 0.5
            p, m = _warp(img, scale, off, off, side, side)
            codes.append(code)
            patches.append(p)
            masks.append(m & disc)
        return Matcher(codes, patches, masks, reach=2)

    # ------------------------------------------------------------ đọc ảnh
    @staticmethod
    def fits(img):
        """Ảnh client đủ cao và không hẹp hơn 16:9 (canon() đọc được)."""
        h, w = img.shape[:2]
        return h >= 300 and w / h >= 1.76

    @staticmethod
    def canon(img):
        """Ảnh client BGR -> ảnh cao 428 px, hoặc None nếu cửa sổ hẹp hơn 16:9."""
        if not DraftVision.fits(img):
            return None
        h, w = img.shape[:2]
        interp = cv2.INTER_AREA if h > CANON_H else cv2.INTER_LINEAR
        return cv2.resize(img, (round(w * CANON_H / h), CANON_H), interpolation=interp)

    @staticmethod
    def _x(canon, x, anchor):
        if anchor == 'l':
            return x * S
        w = canon.shape[1]
        return w - (REF_W - x) * S if anchor == 'r' else w / 2 + (x - REF_W / 2) * S

    def label(self, canon):
        """Chữ trên đồng hồ: (tên hoặc None, điểm)."""
        x0, x1 = (round(self._x(canon, x, 'c')) for x in LABEL_BOX[:2])
        y0, y1 = (round(y * S) for y in LABEL_BOX[2:])
        roi = cv2.cvtColor(canon[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
        best = (None, 0.0)
        if roi.max() < 60:
            return best
        for name, tmpl in self.labels.items():
            s = float(cv2.matchTemplate(roi, tmpl, cv2.TM_CCOEFF_NORMED).max())
            if s > best[1]:
                best = (name, s)
        return best if best[1] >= LABEL_MIN else (None, best[1])

    def card(self, canon, side, i, known=None):
        """Thẻ thứ i (0-4) của 'me' / 'opp': dict(hero, state, score, gap, gain); hero None = trống hoặc không chắc.

        known: tướng đã nhận ở thẻ này từ trước. Thẻ bị ban tối và có hiệu ứng lửa nên khó nhận lại tên; khi đó
        `dimmed` cho biết thẻ có phải chính tướng ấy nhưng bị tối đi không.
        """
        x0, x1, y0, y1 = PATCH[side, i == GUARD]
        cx = self._x(canon, (x0 + x1) / 2, 'l' if side == 'me' else 'r') - 0.5
        cy = (CARD_TOP[i] + (y0 + y1) / 2) * S - 0.5
        code, score, gap, gain, k = self.cards[side, i == GUARD].match(canon, cx, cy, known)
        out = {'hero': None, 'state': 'empty', 'guess': code, 'score': round(score, 3), 'gap': round(gap, 3),
               'gain': round(gain, 2), 'dimmed': bool(k and k[0] >= DIM_MIN and k[1] < GAIN_HELD)}
        if score >= HERO_MIN and gap >= HERO_GAP:
            out['hero'] = code
            out['state'] = 'locked' if gain >= GAIN_LOCKED else 'held' if gain >= GAIN_HELD else 'dark'
        return out

    def preban(self, canon, i):
        cx = self._x(canon, PREBAN_X[i], 'c') - 0.5
        code, score, gap, gain, _ = self.prebans.match(canon, cx, PREBAN_Y * S - 0.5)
        ok = score >= PREBAN_MIN and gap >= PREBAN_GAP and gain >= GAIN_LOCKED
        return {'hero': code if ok else None, 'guess': code, 'score': round(score, 3), 'gap': round(gap, 3),
                'gain': round(gain, 2)}

    def read(self, img, known=None):
        """Đọc cả màn hình. None nếu đây không phải màn draft. known: {'me': [5 tướng đã nhận], 'opp': [...]}."""
        canon = self.canon(img)
        if canon is None:
            return None
        stage, score = self.label(canon)
        if stage is None:
            return None
        known = known or {'me': [None] * 5, 'opp': [None] * 5}
        return {'stage': stage, 'stage_score': round(score, 3),
                'me': [self.card(canon, 'me', i, known['me'][i]) for i in range(5)],
                'opp': [self.card(canon, 'opp', i, known['opp'][i]) for i in range(5)],
                'prebans': [self.preban(canon, i) for i in range(4)] if stage in ('my_turn', 'opp_turn') else None}
