"""Two independent readers (k-NN per digit from assets/digits.npz, whole-digit templates from glyphs.npz) must
agree, because the moving light streak can make k-NN confidently wrong. None if unsure."""
from __future__ import annotations

import re
import threading

import cv2
import numpy as np

GLYPH = (12, 16)
WHITE_THRESHOLD = 170
CUT_THRESHOLD = 120
GLYPH_MIN_SCORE = 0.70
GLYPH_MARGIN = 0.04
GLYPH_PAD = 1
DIGIT_MIN_HEIGHT = 9
HALF_PIXEL_VIEWS = ((1, 0), (0, 1), (1, 1))
VIEWS_THAT_AGREE = 2
JOINED_MIN_WIDTH = 10
DIGIT_MIN_WIDTH = 4
NUMBER_RE = re.compile(r'^\d{1,3}(,\d{3})*$')


MAX_GAP = 8
EDGE = 2
MAX_START = 9


def is_digit(w, h, a):
    """Shared by k-NN (segment_ex) and templates (glyph_boxes) so both always cut digits the same way."""
    return DIGIT_MIN_HEIGHT <= h <= 20 and w <= 13 and a >= 8


def split_joined(gray, x, y, w, h):
    """Returns [(x, y, w, h)] of the digits in a wide blob of 2 or 3 joined digits, cut at the least bright column."""
    if w < JOINED_MIN_WIDTH:
        return [(x, y, w, h)]
    ink = gray[y:y + h, x:x + w].astype(np.int64).sum(axis=0)
    inner = ink[DIGIT_MIN_WIDTH:w - DIGIT_MIN_WIDTH]
    cut = DIGIT_MIN_WIDTH + int(inner.argmin())
    out = []
    for a, b in ((x, x + cut), (x + cut, x + w)):
        rows = np.flatnonzero((gray[y:y + h, a:b] > WHITE_THRESHOLD).any(axis=1))
        cols = np.flatnonzero((gray[y:y + h, a:b] > WHITE_THRESHOLD).any(axis=0))
        if len(rows):
            top, left = y + int(rows[0]), a + int(cols[0])
            out += split_joined(gray, left, top, int(cols[-1] - cols[0]) + 1, int(rows[-1] - rows[0]) + 1)
    return out


def segment_ex(img, box, joined=False):
    """Returns (tokens, (x_left, x_right) in image coordinates) or ([], None) if unsure. Token: ('d', vector) or
    (',', None). `joined`: also split joined digits (split_joined)."""
    x0, y0, x1, y1 = box
    gray = img[y0:y1, x0:x1].min(axis=2)
    mask = (gray > WHITE_THRESHOLD).astype(np.uint8)
    n, _, st, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    digits, small = [], []
    for i in range(1, n):
        x, y, w, h, a = (int(v) for v in st[i])
        if is_digit(w, h, a) or (joined and w > 13 and DIGIT_MIN_HEIGHT <= h <= 20):
            for x, y, w, h in split_joined(gray, x, y, w, h) if joined else [(x, y, w, h)]:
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
    for x, w, y, h in small:
        if y >= mid and y + h >= bottom - 2:
            tokens.append((x, x + w, ',', None))
    tokens.sort(key=lambda t: t[0])
    chain = [tokens[0]]
    for t in tokens[1:]:
        gap = t[0] - chain[-1][1]
        if gap > MAX_GAP:
            if t[2] == 'd' and gap <= 2 * MAX_GAP:
                return [], None
            break
        chain.append(t)
    if chain[0][2] != 'd' or chain[-1][2] != 'd':
        return [], None
    if chain[0][0] < EDGE or chain[-1][1] > (x1 - x0) - EDGE:
        return [], None
    if chain[0][0] > MAX_START:
        return [], None
    return [(kind, v) for _, _, kind, v in chain], (x0 + chain[0][0], x0 + chain[-1][1])


def segment(img, box):
    return segment_ex(img, box)[0]


def glyph_boxes(gray):
    """Returns (x, y, w, h) of each digit, left to right. Used only to build templates."""
    mask = (gray > WHITE_THRESHOLD).astype(np.uint8)
    n, _, st, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    out = [tuple(int(v) for v in st[i][:4]) for i in range(1, n) if is_digit(st[i][2], st[i][3], st[i][4])]
    return sorted(out)


class GlyphReader:
    """Second reader: slides whole-digit templates without threshold segmentation, so it vetoes k-NN mis-splits.
    Measured on 1,904 reads at 901-1280px windows: 1,897 right, 7 unread, 0 wrong."""

    def __init__(self, path):
        data = np.load(path)
        self.templates = []
        off = 0
        for d, (h, w) in zip(data['digits'], data['sizes']):
            self.templates.append((int(d), data['pixels'][off:off + h * w].reshape(h, w).astype(np.float32)))
            off += h * w

    def read(self, img, box):
        return self.read_ex(img, box)[0]

    @staticmethod
    def height(bright, a, b):
        rows = np.flatnonzero(bright[:, a + 1:max(a + 2, b - 1)].any(axis=1))
        return int(rows[-1] - rows[0]) + 1 if len(rows) else 0

    def read_ex(self, img, box):
        """Returns (number, [margin of each digit, left to right]) or (None, None). Margin = best digit score minus the
        best other digit at the same place (always >= GLYPH_MARGIN when read)."""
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
        bright = raw > WHITE_THRESHOLD
        top = best.max(axis=0)
        taken, low = [], []
        for x in np.argsort(-top):
            score = float(top[x])
            if score < GLYPH_MIN_SCORE:
                break
            d = int(best[:, x].argmax())
            w = int(width[d, x])
            if not ink[:, x + 1:max(x + 2, x + w - 1)].any():
                continue
            if self.height(bright, x, x + w) < DIGIT_MIN_HEIGHT:
                low.append(int(x))
                continue
            if any(not (x + w - 2 <= a or x >= b - 2) for a, b, *_ in taken):
                continue
            others = np.delete(best[:, max(0, x - 1):x + 2].max(axis=1), d)
            taken.append((int(x), int(x + w), d, score, score - float(others.max())))
        if not taken:
            return None, None
        taken.sort()
        chain = [taken[0]]
        for c in taken[1:]:
            if c[0] - chain[-1][1] > MAX_GAP + 2:
                break
            chain.append(c)
        end = chain[-1][1]
        if any(end - 2 <= x <= end + MAX_GAP + 2 for x in low):
            return None, None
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


def half_pixel_view(img, box, dx, dy):
    """Returns (image of `box` shifted half a pixel right (dx) / down (dy), new box)."""
    x0, y0, x1, y1 = box
    top = max(0, y0 - 3)
    part = img[top:y1 + 3 + dy, x0:x1 + dx].astype(np.uint16)
    if dx:
        part = (part[:, :-1] + part[:, 1:] + 1) >> 1
    if dy:
        part = (part[:-1] + part[1:] + 1) >> 1
    return part.astype(np.uint8), (0, y0 - top, part.shape[1], y1 - top)


class NumberReader:
    MIN_MARGIN = 0.02
    AGREE_MARGIN = 0.01
    GLYPH_SURE = 0.06

    def __init__(self, samples_path, glyphs_path):
        data = np.load(samples_path)
        self.X = data['X'].astype(np.float32)
        self.Y = data['Y'].astype(np.int64)
        self._same = {int(c): np.flatnonzero(self.Y == c) for c in np.unique(self.Y)}
        self.local = threading.local()
        self.glyphs = GlyphReader(glyphs_path)

    def distances(self, v):
        """Writes into a preallocated buffer: ~3x faster, and bit-identical to np.abs(self.X - v).mean(axis=1)
        (same float32 operations, same summation order)."""
        buf = getattr(self.local, 'buf', None)
        if buf is None:
            buf = self.local.buf = np.empty_like(self.X)
        np.subtract(self.X, v, out=buf, casting='no')
        np.abs(buf, out=buf)
        return buf.mean(axis=1)

    def _nearest(self, img, box, joined=False):
        """Returns (text, [margin of each digit, left to right], extent); the text may be no valid number."""
        tokens, extent = segment_ex(img, box, joined)
        text, margins = '', []
        for kind, v in tokens or ():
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
        return text, margins, extent

    def describe(self, img, box):
        """For the log: what each reader saw, also when it was refused."""
        text, margins, _ = self._nearest(img, box)
        value, gaps = self.glyphs.read_ex(img, box)
        return (f'reader 1={text!r} margins={[round(m, 3) for m in margins]} (limit {self.MIN_MARGIN}), '
                f'reader 2={value} margins={[round(float(g), 3) for g in gaps or ()]}')

    def _read_knn_margins(self, img, box, joined=False):
        """Returns (best value, [margin of each digit, left to right], extent) or (None, None, None)."""
        text, margins, extent = self._nearest(img, box, joined)
        if not NUMBER_RE.match(text):
            return None, None, None
        return int(text.replace(',', '')), margins, extent

    def read_knn_ex(self, img, box, margin=None):
        """Returns (value, confident, x extent) or (None, False, None). `margin`: one value or a per-digit list, left to
        right (default MIN_MARGIN); a list whose length differs from the digit count means not confident."""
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
        """A static screen recaptures identically, so retries use half-pixel shifted views; a shifted result needs
        VIEWS_THAT_AGREE views with the same number and none with a different one."""
        for joined in (False, True):
            value = self.read_once(img, box, accept, joined)
            if value is not None:
                return value
        seen = [v for v in (self.read_once(*half_pixel_view(img, box, dx, dy), accept) for dx, dy in HALF_PIXEL_VIEWS)
                if v is not None]
        return seen[0] if len(seen) >= VIEWS_THAT_AGREE and seen.count(seen[0]) == len(seen) else None

    def read_once(self, img, box, accept=None, joined=False):
        """Both readers must give the same number; unsure k-NN needs AGREE_MARGIN or GLYPH_SURE per digit.
        `accept`: expected number. If reader 2 reads nothing and a confident k-NN reads exactly this, accept it;
        a different number from reader 2 still vetoes."""
        value, margins, _ = self._read_knn_margins(img, box, joined)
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


def build_samples(images_with_truth, widths):
    X, Y = [], []
    for img, values, boxes in images_with_truth:
        for W in widths:
            norm = simulate_width(img, W)
            for box, val in zip(boxes, values):
                digits = [v for kind, v in segment(norm, box) if kind == 'd']
                text = str(val)
                if len(digits) != len(text):
                    continue
                X.extend(digits)
                Y.extend(int(c) for c in text)
    return np.array(X, dtype=np.float32), np.array(Y, dtype=np.int64)


def simulate_width(img, W):
    if W == img.shape[1]:
        return img
    H = round(W * img.shape[0] / img.shape[1])
    sim = cv2.resize(img, (W, H), interpolation=cv2.INTER_AREA if W < img.shape[1] else cv2.INTER_CUBIC)
    return cv2.resize(sim, (img.shape[1], img.shape[0]),
                      interpolation=cv2.INTER_AREA if W > img.shape[1] else cv2.INTER_LINEAR)


def build_glyphs(images_with_truth, widths):
    """An item may have a 4th element with its own widths, (None,) = original size.
    Returns (digits, sizes, pixels) for glyphs.npz."""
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
                    continue
                for (x, y, w, h), ch in zip(gb, text):
                    patch = gray[max(0, y - GLYPH_PAD):y + h + GLYPH_PAD, max(0, x - GLYPH_PAD):x + w + GLYPH_PAD]
                    bins.setdefault((int(ch), patch.shape), []).append(patch)
    keys = sorted(bins)
    digits = np.array([d for d, _ in keys], np.int64)
    sizes = np.array([shape for _, shape in keys], np.int64)
    pixels = np.concatenate([np.mean(bins[k], axis=0).ravel() for k in keys]).astype(np.float32)
    return digits, sizes, pixels
