"""Bulk Enhancement (4x4), Enhance Equipment and Substat Modification data structures and readers.

Coordinates refer to a centered 16:9 1920x1080 canonical frame.
"""
import re
from pathlib import Path
from typing import NamedTuple

import cv2
import numpy as np

import inventory as inv
import score

GRID_ROWS = 4
GRID_COLS = 4
GRID_SLOTS = GRID_ROWS * GRID_COLS
BULK_MIN_W = 1280
ENHANCE_MIN_W = 960
UNIT_DIGIT_LEVEL = {'5': 85, '8': 88, '0': 90}
BULK_MODEL = Path(__file__).with_name('bulk.npz')
ENHANCE_MODEL = Path(__file__).with_name('enhance.npz')

CARD_XS = (24, 390, 756, 1122)
CARD_YS = (192, 385, 579, 772)
CARD_W, CARD_H = 357, 185
SUB_YS = ((52, 84), (84, 114), (114, 146), (146, 178))


class ItemPanel(NamedTuple):
    """Where the left item panel of a screen has its rows, as y ranges of the 1920x1080 frame."""
    anchor: str
    subs: tuple
    points: tuple
    set_name: tuple
    set_icon: tuple


ENHANCE_PANEL = ItemPanel('anchor_enhance', ((410, 448), (448, 486), (486, 524), (524, 562)),
                          (602, 642), (660, 698), (650, 710))
MODIFY_PANEL = ItemPanel('anchor_modify', ((399, 435), (435, 470), (470, 505), (505, 540)),
                         (571, 611), (636, 674), (625, 685))


def canon_16x9(frame, min_w=960):
    """Warp centered 16:9 content onto 1920x1080; returns None if content width < min_w."""
    if frame is None or frame.ndim != 3:
        return None
    h, w = frame.shape[:2]
    if h < 1 or w < 1:
        return None
    if w / h >= 16 / 9:
        scale = h / 1080.0
        ox, oy = (w - 1920.0 * scale) / 2.0, 0.0
    else:
        scale = w / 1920.0
        ox, oy = 0.0, (h - 1080.0 * scale) / 2.0
    if 1920.0 * scale < min_w - 1:
        return None
    matrix = np.float32([[scale, 0, ox], [0, scale, oy]])
    return cv2.warpAffine(frame, matrix, (1920, 1080), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)


def neutral_mask(bgr, min_val=105, max_sat=45):
    hi = bgr.max(axis=2)
    lo = bgr.min(axis=2)
    return np.where((hi > min_val) & (hi - lo < max_sat), hi, 0).astype(np.uint8)


def bright_neutral_mask(bgr, min_val=145, max_sat=45):
    return neutral_mask(bgr, min_val=min_val, max_sat=max_sat)


def orange_mask(bgr):
    b = bgr[:, :, 0].astype(np.int16)
    g = bgr[:, :, 1].astype(np.int16)
    r = bgr[:, :, 2].astype(np.int16)
    ok = (r > 160) & (r - b > 70) & (g < 210)
    return np.where(ok, bgr[:, :, 2], 0).astype(np.uint8)


def gold_mask(bgr):
    return cv2.inRange(bgr, (0, 140, 165), (130, 255, 255))


def white_ink(bgr, thr=185):
    lo = bgr.min(axis=2)
    return np.where(lo > thr, lo, 0).astype(np.uint8)


def _badge_pill_ink(patch, *, thr, min_orange, ksize):
    """Mask white '+N' ink to the interior of the orange enhancement pill to avoid item-icon bleed."""
    bb = patch[:, :, 0].astype(np.int16)
    br = patch[:, :, 2].astype(np.int16)
    orange = ((br > 175) & (br - bb > 90)).astype(np.uint8)
    if int(orange.sum()) <= min_orange:
        return None
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ksize, ksize))
    pill = cv2.morphologyEx(orange, cv2.MORPH_CLOSE, k)
    return np.where(pill > 0, white_ink(patch, thr=thr), 0).astype(np.uint8)


def roll_count_ink(name_bgr):
    """Returns (count, mark, ink) of a row without an orange (new) count: [(a, b), ...] of '(', digit, ')' after the name,
    (a, b) of what stands alone at the far right (the mark of a modified substat), each None when missing, and the row's
    ink at full contrast. The text is dim: 90-125 on a background up to 50, which glows on Enhance Equipment."""
    ink = neutral_mask(name_bgr, min_val=62, max_sat=45)
    ink = np.clip(ink.astype(np.float32) * (255.0 / max(int(ink.max()), 1)), 0, 255).astype(np.uint8)
    spans = [(a, b) for a, b in char_spans(ink, thr=130)
             if b - a >= 2 and (ink[8:, a:b] > 130).any()]      # not the tail of a g in the row above
    mark = None
    if len(spans) > 1 and 18 <= spans[-1][1] - spans[-1][0] <= 28 and spans[-1][0] - spans[-2][1] >= 12:
        mark = spans.pop()
    if len(spans) < 4 or spans[-3][0] - spans[-4][1] < 7 or any(spans[i][1] - spans[i][0] > 7 for i in (-3, -1)):
        return None, mark, ink
    return spans[-3:], mark, ink


def char_spans(mask, *, thr=80, max_gap=0):
    ink = (mask > thr).any(axis=0)
    if max_gap > 0 and ink.any():
        k = np.ones((1, max_gap + 1), np.uint8)
        ink = cv2.dilate(ink.astype(np.uint8)[None, :], k)[0] > 0
    if not ink.any():
        return []
    return [(int(a), int(b)) for a, b in np.flatnonzero(np.diff(np.r_[False, ink, False])).reshape(-1, 2)]


def _read_spans(reader, mask, *, thr=75):
    """Read character spans, bridging 2-3 fragments inside upscaled '%' glyphs when needed."""
    spans = [(a, b) for a, b in char_spans(mask, thr=thr) if b - a >= 2]
    if not spans:
        return None
    chars = []
    i = 0
    while i < len(spans):
        a, b = spans[i]
        ch = reader.read_char(mask[:, a:b])
        if ch is None:
            for k in (2, 3):
                if i + k <= len(spans):
                    nb = spans[i + k - 1][1]
                    if 17 <= nb - a <= 23 and all(spans[j + 1][0] - spans[j][1] <= 5 for j in range(i, i + k - 1)):
                        if reader.read_char(mask[:, a:nb]) == '%':
                            ch = '%'
                            i += k - 1
                            break
        if ch is None and 36 <= b - a <= 48:
            # A digit that touches its '%' (4% on small screens): cut at the faintest column.
            cut = a + 12 + int(np.argmin(mask[:, a + 12:a + 20].sum(axis=0, dtype=np.int64)))
            digit = reader.read_char(mask[:, a:cut])
            if digit and digit.isdigit() and reader.read_char(mask[:, cut:b]) == '%':
                ch = digit + '%'
        if ch is None:
            return None
        chars.append(ch)
        i += 1
    return ''.join(chars)


def _read_orange_paren(digit_reader, mask, *, thr=70, max_gap=1):
    """Read orange '(k)' / '(+N%)' text; at 960p thin outer parens may fail to match so allow dropping <=8 px edges."""
    direct = _read_spans(digit_reader, mask, thr=thr)
    if direct:
        return direct
    spans = [(a, b) for a, b in char_spans(mask, thr=thr, max_gap=max_gap) if b - a >= 2]
    if not spans:
        return None
    chars = []
    for i, (a, b) in enumerate(spans):
        ch = digit_reader.read_char(mask[:, a:b])
        if ch is None and (i == 0 or i == len(spans) - 1) and (b - a) <= 8:
            continue
        if ch is None:
            return None
        chars.append(ch)
    return ''.join(chars) if chars else None


def crop_ink(mask, thr=80):
    ys, xs = np.where(mask > thr)
    if not len(xs):
        return None
    return mask[int(ys.min()):int(ys.max()) + 1, int(xs.min()):int(xs.max()) + 1]


def glyph_feature(raw, thr=80, normalize=False):
    crop = crop_ink(raw, thr=thr)
    if crop is None:
        return None
    resized = cv2.resize(crop, (16, 22), interpolation=cv2.INTER_AREA).astype(np.float32)
    if not normalize:
        return resized / 255.0
    mx = float(resized.max())
    return resized / mx if mx > 1.0 else None


def scale_glyph(raw, target_h, thr=80):
    crop = crop_ink(raw, thr=thr)
    if crop is None:
        return None
    h, w = crop.shape
    nw = max(2, round(w * target_h / h))
    scaled = cv2.resize(crop, (nw, target_h), interpolation=cv2.INTER_AREA)
    mx = max(int(scaled.max()), 1)
    norm = np.clip(scaled.astype(np.float32) * (255.0 / mx), 0, 255).astype(np.uint8)
    return np.where(norm > thr, norm, 0).astype(np.uint8)


class DigitReader:
    """Two-pass glyph reader: nearest-neighbour MSE + bordered TM_CCOEFF_NORMED."""

    def __init__(self, templates, *, thr=80, max_dist=0.14, min_cc=0.62, split_w=None, normalize=False):
        self.templates = [(k, t) for k, t in templates if crop_ink(t, thr=thr) is not None]
        self.thr = thr
        self.max_dist = max_dist
        self.min_cc = min_cc
        self.split_w = split_w
        self.normalize = normalize
        self.features = (np.stack([glyph_feature(t, thr=thr, normalize=normalize) for _, t in self.templates])
                         if self.templates else None)

    def _split(self, raw):
        boxes = char_spans(raw, thr=self.thr)
        if not self.split_w:
            return boxes
        out = []
        for a, b in boxes:
            if b - a >= self.split_w and self.read_char(raw[:, a:b]) != '%':
                # Split merged bold digits near the vertical minimum.
                col_s = raw[:, a + 4:b - 4].sum(axis=0)
                if len(col_s):
                    mid = a + 4 + int(np.argmin(col_s))
                    out.append((a, mid))
                    out.append((mid, b))
                    continue
            out.append((a, b))
        return out

    def _read_char_soft(self, cell):
        if self.features is None:
            return None
        f = glyph_feature(cell, thr=self.thr, normalize=self.normalize)
        if f is None:
            return None
        dists = np.mean((self.features - f) ** 2, axis=(1, 2))
        idx = int(np.argmin(dists))
        if dists[idx] > self.max_dist:
            return None
        expected = self.templates[idx][0]
        # Normalized 16x22 correlation is robust across upscaled 1280x720..2520x1080 frames.
        fn = (f - f.mean()) / (f.std() + 1e-6)
        best_cc, best_key = -1.0, ''
        for (key, _), tf in zip(self.templates, self.features):
            tn = (tf - tf.mean()) / (tf.std() + 1e-6)
            cc = float((fn * tn).mean())
            if cc > best_cc:
                best_cc, best_key = cc, key
        if best_cc < self.min_cc or best_key != expected:
            return None
        return expected

    def read_char(self, cell):
        return self._read_char_soft(cell)

    def read(self, raw, *, skip_comma=False):
        boxes = self._split(raw)
        if not boxes:
            return None
        line_top = line_h = 0
        if skip_comma:
            ys = np.where((raw > self.thr).any(axis=1))[0]
            if len(ys):
                line_top = int(ys.min())
                line_h = int(ys.max()) - line_top + 1
        chars = []
        for a, b in boxes:
            if skip_comma and line_h > 0 and b - a <= 10:
                cys = np.where((raw[:, a:b] > self.thr).any(axis=1))[0]
                if len(cys):
                    cy0, cy1 = int(cys.min()), int(cys.max())
                    if (cy1 - cy0 + 1) <= 0.55 * line_h and cy0 >= line_top + 0.45 * line_h:
                        continue
            ch = self.read_char(raw[:, a:b])
            if ch is None:
                return None
            chars.append(ch)
        return ''.join(chars)


def _match_icon(templates, raw, min_score=0.68):
    """Contrast-normalized grayscale icon matching."""
    g = cv2.cvtColor(raw, cv2.COLOR_BGR2GRAY) if raw.ndim == 3 else raw
    best = {}
    for key, tmpl in templates:
        tg = cv2.cvtColor(tmpl, cv2.COLOR_BGR2GRAY) if tmpl.ndim == 3 else tmpl
        if g.shape[0] < tg.shape[0] or g.shape[1] < tg.shape[1]:
            continue
        sim = float(cv2.matchTemplate(g, tg, cv2.TM_CCOEFF_NORMED).max())
        if sim > best.get(key, -1.0):
            best[key] = sim
    if not best:
        return None
    ranked = sorted(best.items(), key=lambda kv: kv[1], reverse=True)
    if ranked[0][1] < min_score:
        return None
    return ranked[0][0]


def _match_anchor(gray, tmpl, region, min_score=0.78):
    x0, y0, x1, y1 = region
    area = gray[y0:y1, x0:x1]
    if area.shape[0] < tmpl.shape[0] or area.shape[1] < tmpl.shape[1]:
        return False
    val = float(cv2.matchTemplate(area, tmpl, cv2.TM_CCOEFF_NORMED).max())
    return val >= min_score


def _load_npz(path):
    groups = {}
    with np.load(path) as data:
        for name in data.files:
            parts = name.split(':', 2)
            if len(parts) == 3:
                groups.setdefault(parts[0], []).append((parts[1], data[name]))
            else:
                groups[name] = data[name]
    return groups


def _rolls_valid(subs, rolls, rarity, enhance, level, mod=None):
    if rolls is None:
        return True
    if not isinstance(rolls, (list, tuple)) or len(rolls) != len(subs):
        return False
    total = score.upgrades_done(rarity, score.MAX_ENHANCE if level == score.REFORGED_LEVEL else enhance)
    if any(type(n) is not int or not 1 <= n <= score.MAX_ROLLS for n in rolls):
        return False
    if sum(n - 1 for n in rolls) != total:
        return False
    if level in score.LEVELS:
        for i, ((stat, value), n) in enumerate(zip(subs, rolls)):
            if mod is not None and i == mod:
                lo, hi = score._mod_range(stat, n, level)
            else:
                lo, hi = score.value_range(stat, n, level, rarity)
            if not lo <= value <= hi:
                return False
    return True


def _subs_valid(slot, main, subs, mod):
    if mod is not None and mod not in range(len(subs)):
        return False
    seen = {main}
    for item in subs:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            return False
        stat, value = item
        if (stat not in score.STATS or stat in seen or not score.slot_sub_valid(slot, stat)
                or type(value) is not int or value <= 0):
            return False
        seen.add(stat)
    return True


def resolve_level_from_unit_digit(unit_digit, main, enhance, shown, subs, points,
                                  allowed_levels=score.LEVELS):
    """Map the lock-uncovered ones digit ('5'->85, '8'->88, '0'->90) and verify via main_shown + game_score."""
    level = UNIT_DIGIT_LEVEL.get(str(unit_digit).strip())
    if level is None or level not in allowed_levels:
        return None
    if type(enhance) is not int or not 0 <= enhance <= score.MAX_ENHANCE:
        return None
    if level == score.REFORGED_LEVEL and enhance != score.MAX_ENHANCE:
        return None
    if main not in score.STATS or not _subs_valid(None, main, subs, None):
        return None
    if score.main_shown(main, level, enhance) != shown:
        return None
    if score.game_score(main, subs, level, enhance) != points:
        return None
    return level


def resolve_level(tens_digit, ones_digit, main, enhance, shown, subs, points, allowed_levels=None):
    """Resolve full level (1..90) from tens+ones digits, handling lock-covered tens digits."""
    ones = str(ones_digit).strip() if ones_digit is not None else ''
    if len(ones) != 1 or not ones.isdigit():
        return None
    tens = str(tens_digit).strip() if tens_digit is not None else ''
    full_level = int(tens + ones) if (len(tens) == 1 and tens in '123456789') else None
    if type(enhance) is not int or not 0 <= enhance <= score.MAX_ENHANCE:
        return None
    if main not in score.STATS or not _subs_valid(None, main, subs, None):
        return None
    if full_level in score.LEVELS or (full_level is None and ones in UNIT_DIGIT_LEVEL):
        lv = resolve_level_from_unit_digit(ones, main, enhance, shown, subs, points, allowed_levels=score.LEVELS)
        if lv is not None and (full_level is None or full_level == lv):
            return lv if (allowed_levels is None or lv in allowed_levels) else None
    if not (type(shown) is int and shown > 0
            and abs(score.game_score_from_shown(main, shown, subs) - points) <= 1):
        return None
    if full_level is not None and score.MIN_LEVEL <= full_level <= score.MAX_LEVEL:
        if full_level == score.REFORGED_LEVEL and enhance != score.MAX_ENHANCE:
            return None
        return full_level if (allowed_levels is None or full_level in allowed_levels) else None
    if full_level is None:
        inferred = 80 if (ones == '0' and score.main_shown(main, 85, enhance) == shown) else (70 + int(ones))
        return inferred if (allowed_levels is None or inferred in allowed_levels) else None
    return None


def _gains_valid(subs, rolls, gains, rarity, level, mod=None):
    if gains is None:
        return True
    if len(gains) != len(subs):
        return False
    for i, ((stat, value), n, gain) in enumerate(zip(subs, rolls, gains)):
        if mod is not None and i == mod:
            continue
        if type(gain) is not int or gain < 0:
            return False
        if gain > 0:
            if n <= 1:
                return False
            if level in score.LEVELS:
                lo1, hi1 = score.value_range(stat, 1, level, rarity)
                lo_g, hi_g = score.value_range(stat, n - 1, level, rarity)
                if not (lo1 <= value - gain <= hi1 and lo_g <= gain <= hi_g):
                    return False
    return True


class EnhanceReading(NamedTuple):
    level: int
    rarity: str
    enhance: int
    slot: str
    gear_set: str | None
    main: str
    shown: int
    subs: list
    rolls: list
    gains: list
    points: int
    mod: int | None
    locked: bool
    equipped: bool

    def valid(self):
        if (type(self.level) is not int or self.level not in score.LEVELS
                or self.rarity not in score.RARITIES
                or self.slot not in score.SLOTS or self.main not in score.SLOT_MAINS[self.slot]
                or (self.gear_set is not None and self.gear_set not in score.SETS)
                or type(self.enhance) is not int or not 0 <= self.enhance <= score.MAX_ENHANCE
                or (self.level == score.REFORGED_LEVEL and self.enhance != score.MAX_ENHANCE)
                or len(self.subs) != score.expected_subs(self.rarity, self.enhance)
                or self.rolls is None or len(self.rolls) != len(self.subs)
                or len(self.gains) != len(self.subs)):
            return False
        if not _subs_valid(self.slot, self.main, self.subs, self.mod):
            return False
        if not _rolls_valid(self.subs, self.rolls, self.rarity, self.enhance, self.level, self.mod):
            return False
        if not _gains_valid(self.subs, self.rolls, self.gains, self.rarity, self.level, self.mod):
            return False
        return (score.main_shown(self.main, self.level, self.enhance) == self.shown
                and score.game_score(self.main, self.subs, self.level, self.enhance) == self.points)

    def to_item(self):
        return {
            'level': self.level,
            'rarity': self.rarity,
            'enhance': self.enhance - self.enhance % score.ROLL_EVERY,
            'slot': self.slot,
            'set': self.gear_set,
            'main': self.main,
            'mod': self.mod,
            'subs': [{'stat': s, 'value': v} for s, v in self.subs]
                    + [{'stat': None, 'value': None}] * (score.MAX_SUBS - len(self.subs)),
        }


class BulkCell(NamedTuple):
    index: int
    level: int
    rarity: str
    enhance: int
    main: str
    shown: int
    subs: list
    rolls: list
    gains: list
    points: int
    slot: str | None = None
    gear_set: str | None = None
    mod: int | None = None
    sub4_locked: bool = False

    def valid(self):
        if (type(self.index) is not int or not 0 <= self.index < GRID_SLOTS
                or type(self.level) is not int or not score.MIN_LEVEL <= self.level <= score.MAX_LEVEL
                or self.rarity not in score.RARITIES
                or (self.slot is not None and (self.slot not in score.SLOTS or self.main not in score.SLOT_MAINS[self.slot]))
                or (self.gear_set is not None and self.gear_set not in score.SETS)
                or self.main not in score.STATS
                or type(self.enhance) is not int or not 0 <= self.enhance <= score.MAX_ENHANCE
                or (self.level == score.REFORGED_LEVEL and self.enhance != score.MAX_ENHANCE)
                or len(self.subs) != score.expected_subs(self.rarity, self.enhance)
                or (len(self.subs) < score.MAX_SUBS and not self.sub4_locked)
                or (len(self.subs) == score.MAX_SUBS and self.sub4_locked)
                or (self.gains is not None and len(self.gains) != len(self.subs))):
            return False
        if not _subs_valid(self.slot, self.main, self.subs, self.mod):
            return False
        if not _rolls_valid(self.subs, self.rolls, self.rarity, self.enhance, self.level, self.mod):
            return False
        if not _gains_valid(self.subs, self.rolls, self.gains, self.rarity, self.level, self.mod):
            return False
        if self.level in score.LEVELS:
            return (score.main_shown(self.main, self.level, self.enhance) == self.shown
                    and score.game_score(self.main, self.subs, self.level, self.enhance) == self.points)
        return (type(self.shown) is int and self.shown > 0
                and abs(score.game_score_from_shown(self.main, self.shown, self.subs) - self.points) <= 1)

    def to_item(self):
        return {
            'level': self.level,
            'rarity': self.rarity,
            'enhance': self.enhance - self.enhance % score.ROLL_EVERY,
            'slot': self.slot,
            'set': self.gear_set,
            'main': self.main,
            'mod': self.mod,
            'subs': [{'stat': s, 'value': v} for s, v in self.subs]
                    + [{'stat': None, 'value': None}] * (score.MAX_SUBS - len(self.subs)),
        }


class BulkGrid(NamedTuple):
    cells: tuple

    def valid(self):
        if len(self.cells) != GRID_SLOTS:
            return False
        found = 0
        for i, cell in enumerate(self.cells):
            if cell is None:
                continue
            if not isinstance(cell, BulkCell) or cell.index != i or not cell.valid():
                return False
            found += 1
        return found > 0


def _infer_bulk_rarity(n_subs, enhance, border_bgr):
    if enhance < 12 and n_subs == 4:
        return 'Epic'
    if enhance < 9 and n_subs == 3:
        return 'Heroic'
    if enhance < 6 and n_subs == 2:
        return 'Rare'
    b, g, r = border_bgr
    if b > r + 25 and b > g + 20:
        return 'Rare'
    if b > 55 and r > 55 and abs(r - b) < 55:
        return 'Heroic'
    return 'Epic'


class BulkReader:
    """Closed-set reader for the 4x4 Bulk Enhancement screen."""

    def __init__(self, path=BULK_MODEL):
        self.path = Path(path)
        self.ready = self.path.is_file()
        if not self.ready:
            return
        g = _load_npz(self.path)
        self.anchor_arrange = g['anchor_arrange']
        self.anchor_plus3 = g['anchor_plus3']
        self.groups = g
        self.score_digits = DigitReader(g['score_glyph'], thr=80, max_dist=0.18, min_cc=0.55)
        self.main_digits = DigitReader(g['main_glyph'], thr=90, max_dist=0.16, min_cc=0.58)
        self.sub_digits = DigitReader(g['sub_glyph'], thr=75, max_dist=0.18, min_cc=0.55)
        self.badge_digits = DigitReader(g['badge_glyph'], thr=110, max_dist=0.18, min_cc=0.52)
        self.level_digits = DigitReader(g['level_glyph'], thr=80, max_dist=0.22, min_cc=0.45)
        self.orange_digits = DigitReader(g['orange_glyph'], thr=70, max_dist=0.22, min_cc=0.48)
        self.main_icons = g['main_icon']
        self.sub_icons = g['sub_icon']
        masks = dict(g.get('set_icon_mask', ()))
        self.set_icons = [(k, bgr, masks[k]) for k, bgr in g.get('set_icon_bgr', ()) if k in masks]

    def _read_card(self, card, idx, allowed_levels):
        # Equipment Score in dark bottom strip of the icon box.
        score_mask = gold_mask(card[136:172, 24:120])
        score_text = self.score_digits.read(score_mask)
        if not score_text or not score_text.isdigit():
            return None
        points = int(score_text)

        # Level digits (borderless y=27..46; tens digit may be covered by lock icon).
        tens_digit = self.level_digits.read_char(gold_mask(card[27:46, 22:35]))
        lv_digit = self.level_digits.read_char(gold_mask(card[27:46, 36:49]))
        if lv_digit is None or not lv_digit.isdigit():
            return None

        # Enhancement badge (+3, +12, +15...).
        b_patch = card[6:38, 86:136]
        ink = _badge_pill_ink(b_patch, thr=185, min_orange=120, ksize=11)
        if ink is not None:
            bt = self.badge_digits.read(ink)
            if not bt or not bt.startswith('+') or not bt[1:].isdigit():
                return None
            enhance = int(bt[1:])
        else:
            enhance = 0

        # Main stat icon & value.
        main_icon_raw = card[6:46, 130:176]
        main_base = _match_icon(self.main_icons, main_icon_raw, min_score=0.62)
        if main_base is None:
            return None
        m_mask = bright_neutral_mask(card[6:48, 174:288], min_val=145, max_sat=45)
        m_text = self.main_digits.read(m_mask, skip_comma=True)
        if not m_text:
            return None
        is_pct = m_text.endswith('%')
        num_str = m_text.removesuffix('%').replace(',', '')
        if not num_str.isdigit():
            return None
        shown = int(num_str)
        main = main_base + '_pct' if (main_base in score.FLAT and is_pct) else main_base
        if (main in score.PERCENT) != is_pct:
            return None

        # 4 substat rows.
        subs = []
        rolls = []
        gains = []
        sub4_locked = False
        for r_idx, (y0, y1) in enumerate(SUB_YS):
            row_bgr = card[y0:y1, 174:352].copy()
            # Clear the bottom corner of the lock button that dips into row 0.
            if r_idx == 0:
                row_bgr[:8, 114:] = 0
            row_mask = np.maximum(orange_mask(row_bgr), neutral_mask(row_bgr, min_val=92, max_sat=45))
            # Drop 1 px icon/border specks.
            spans = [(a, b) for a, b in char_spans(row_mask, thr=75) if b - a >= 2]
            if not spans:
                if r_idx == 3:
                    sub4_locked = True
                continue
            # Split main value from optional "(+gain)(k)": first orange column or first gap >= 8 px.
            cut_x = min(row_mask.shape[1], 62)
            for j in range(1, len(spans)):
                if spans[j][0] - spans[j - 1][1] >= 8:
                    cut_x = min(spans[j - 1][1] + 2, 62)
                    break
            o_cols = np.flatnonzero((orange_mask(row_bgr) > 70).any(axis=0))
            if len(o_cols) and int(o_cols[0]) > 4:
                cut_x = min(cut_x, int(o_cols[0]) - 2)
            v_mask = neutral_mask(row_bgr[:, :cut_x], min_val=92, max_sat=45)
            extra_mask = row_mask[:, cut_x:] if cut_x < row_mask.shape[1] else None
            ico_raw = card[y0:y1, 134:174]
            s_base = _match_icon(self.sub_icons, ico_raw, min_score=0.55)
            if s_base is None:
                return None
            s_text = _read_spans(self.sub_digits, v_mask, thr=75)
            if not s_text:
                return None
            s_pct = s_text.endswith('%')
            s_num = s_text.removesuffix('%').replace(',', '')
            if not s_num.isdigit():
                return None
            s_stat = s_base + '_pct' if (s_base in score.FLAT and s_pct) else s_base
            if (s_stat in score.PERCENT) != s_pct:
                return None
            gain = 0
            roll_n = 1
            if extra_mask is not None and (extra_mask > 70).sum() >= 60:
                o_txt = _read_spans(self.orange_digits, extra_mask, thr=70)
                if not o_txt:
                    return None
                m = re.fullmatch(r'(?:\(\+(\d+)%?\))?\((\d+)\)', o_txt)
                if not m:
                    return None
                gain = int(m.group(1)) if m.group(1) else 0
                roll_n = 1 + int(m.group(2))
            subs.append([s_stat, int(s_num)])
            rolls.append(roll_n)
            gains.append(gain)

        if not subs:
            return None
        level = resolve_level(tens_digit, lv_digit, main, enhance, shown, subs, points,
                              allowed_levels=allowed_levels)
        if level is None:
            return None
        gear_set = inv.match_set_icon(self.set_icons, card[78:144, 74:140], min_score=0.68, min_margin=0.08)
        # Sample icon bottom border color for rarity fallback.
        col = card[115:132, 55:75].mean(axis=1)
        sat = col.max(axis=1) - col.min(axis=1)
        border_bgr = tuple(float(x) for x in col[int(np.argmax(sat))])
        rarity = _infer_bulk_rarity(len(subs), enhance, border_bgr)
        cell = BulkCell(idx, level, rarity, enhance, main, shown, subs, rolls, gains, points,
                        slot=None, gear_set=gear_set, mod=None, sub4_locked=sub4_locked)
        return cell if cell.valid() else None

    def read(self, frame, allowed_levels=None):
        if not self.ready or frame is None:
            return None
        c = canon_16x9(frame, min_w=BULK_MIN_W)
        if c is None:
            return None
        gray = cv2.cvtColor(c, cv2.COLOR_BGR2GRAY)
        if not _match_anchor(gray, self.anchor_arrange, (1190, 100, 1490, 180), min_score=0.78):
            return None
        if not _match_anchor(gray, self.anchor_plus3, (35, 970, 340, 1060), min_score=0.78):
            return None
        cells = []
        for idx in range(GRID_SLOTS):
            r, col = divmod(idx, GRID_COLS)
            x0, y0 = CARD_XS[col], CARD_YS[r]
            card = c[y0:y0 + CARD_H, x0:x0 + CARD_W]
            cells.append(self._read_card(card, idx, allowed_levels))
        grid = BulkGrid(tuple(cells))
        return grid if grid.valid() else None


def _title_rarity_color(title_bgr, title_mask):
    """Disambiguate Epic (red), Rare (blue), and Heroic (purple) Enhance title text by color."""
    if not (title_mask > 0).any():
        return None
    b, g, r = (float(x) for x in title_bgr[title_mask > 0].mean(axis=0))
    if r - b > 45 and r > 150:
        return 'Epic'
    if b - r > 45 and b > 150:
        return 'Rare'
    if b > 130 and r > 110 and g < min(b, r) - 25:
        return 'Heroic'
    return None


class EnhanceReader:
    """Closed-set reader for the item panel of Enhance Equipment and of Substat Modification."""

    def __init__(self, path=ENHANCE_MODEL):
        self.path = Path(path)
        self.ready = self.path.is_file()
        if not self.ready:
            return
        g = _load_npz(self.path)
        self.anchor_score = g['anchor_score']
        self.groups = g
        self.main_digits = DigitReader(g['main_glyph'], thr=90, max_dist=0.16, min_cc=0.58, split_w=24, normalize=True)
        self.sub_digits = DigitReader(g['sub_glyph'], thr=75, max_dist=0.18, min_cc=0.55, normalize=True)
        self.score_digits = DigitReader(g['score_glyph'], thr=80, max_dist=0.16, min_cc=0.58, normalize=True)
        self.badge_digits = DigitReader(g['badge_glyph'], thr=110, max_dist=0.18, min_cc=0.52, split_w=21, normalize=True)
        self.level_digits = DigitReader(g['level_glyph'], thr=80, max_dist=0.20, min_cc=0.52, normalize=True)
        self.orange_digits = DigitReader(g['orange_glyph'], thr=70, max_dist=0.22, min_cc=0.48, normalize=True)
        self.roll_digits = DigitReader(g['roll_glyph'], thr=130, max_dist=0.14, min_cc=0.62, normalize=True)
        masks = dict(g.get('set_icon_mask', ()))
        self.set_icons = [(k, bgr, masks[k]) for k, bgr in g.get('set_icon_bgr', ()) if k in masks]

    def _word_score(self, group, name, raw):
        if group not in self.groups:
            return -1.0
        padded = cv2.copyMakeBorder(raw, 6, 6, 6, 6, cv2.BORDER_CONSTANT)
        best = -1.0
        for key, tmpl in self.groups[group]:
            if key != name or padded.shape[0] < tmpl.shape[0] or padded.shape[1] < tmpl.shape[1]:
                continue
            sim = float(cv2.matchTemplate(padded, tmpl, cv2.TM_CCOEFF_NORMED).max())
            if sim > best:
                best = sim
        return best

    def _match_word(self, group, raw, min_sim=0.68, left_anchor=False):
        if group not in self.groups:
            return None
        if left_anchor:
            raw = crop_ink(raw, thr=80)
            if raw is None:
                return None
        padded = cv2.copyMakeBorder(raw, 6, 6, 6, 6, cv2.BORDER_CONSTANT)
        best = {}
        for key, tmpl in self.groups[group]:
            if padded.shape[0] < tmpl.shape[0] or padded.shape[1] < tmpl.shape[1]:
                continue
            res = cv2.matchTemplate(padded, tmpl, cv2.TM_CCOEFF_NORMED)
            sim = float(res[:, :min(res.shape[1], 16)].max() if left_anchor else res.max())
            if sim > best.get(key, -1.0):
                best[key] = sim
        if not best:
            return None
        ranked = sorted(best.items(), key=lambda kv: kv[1], reverse=True)
        if ranked[0][1] < min_sim:
            return None
        if len(ranked) > 1 and ranked[0][1] - ranked[1][1] < 0.05:
            return None
        return ranked[0][0]

    def read(self, frame):
        if not self.ready or frame is None:
            return None
        c = canon_16x9(frame, min_w=ENHANCE_MIN_W)
        if c is None:
            return None
        gray = cv2.cvtColor(c, cv2.COLOR_BGR2GRAY)
        panel = next((p for p in (ENHANCE_PANEL, MODIFY_PANEL)
                      if _match_anchor(gray, self.groups[p.anchor], (980, 935, 1265, 1050), min_score=0.78)), None)
        if panel is None or not _match_anchor(gray, self.anchor_score, (30, panel.points[0] - 17, 330, panel.points[1] + 23),
                                              min_score=0.78):
            return None

        # Title line (e.g. 'Otherworldly Epic Helmet' or 'Epic Helmet').
        title_bgr = c[160:202, 205:535]
        tc = title_bgr.max(axis=2)
        title_mask = np.where((tc > 125) & (title_bgr.min(axis=2) < 165), tc, 0).astype(np.uint8)
        cr = _title_rarity_color(title_bgr, title_mask)
        if cr and self._word_score('rarity', cr, title_mask) >= 0.68:
            rarity = cr
        else:
            rarity = self._match_word('rarity', title_mask, min_sim=0.68)
        slot = self._match_word('slot', title_mask, min_sim=0.68)
        if rarity is None or slot is None:
            return None

        # Level digits (tens may be covered by lock icon; ones clear of lock and gold border).
        tens_digit = self.level_digits.read_char(gold_mask(c[148:170, 68:84]))
        lv_mask = gold_mask(c[148:170, 85:101])
        lv_digit = self.level_digits.read_char(lv_mask)
        if lv_digit is None or not lv_digit.isdigit():
            return None

        # Enhancement badge (+4, etc.). Only +15 items can be modified; valid() proves it with the main stat.
        b_patch = c[124:176, 150:216]
        ink = _badge_pill_ink(b_patch, thr=170, min_orange=160, ksize=15)
        if panel is MODIFY_PANEL:
            enhance = score.MAX_ENHANCE
        elif ink is not None:
            bt = self.badge_digits.read(ink)
            if not bt or not bt.startswith('+') or not bt[1:].isdigit():
                return None
            enhance = int(bt[1:])
        else:
            enhance = 0

        # Main stat name & value.
        main_name_mask = bright_neutral_mask(c[326:370, 95:355], min_val=135, max_sat=45)
        main_base = self._match_word('main', main_name_mask, min_sim=0.68)
        if main_base is None:
            return None
        m_val_mask = bright_neutral_mask(c[326:370, 360:550], min_val=145, max_sat=45)
        m_text = self.main_digits.read(m_val_mask, skip_comma=True)
        if not m_text:
            return None
        m_pct = m_text.endswith('%')
        m_num = m_text.removesuffix('%').replace(',', '')
        if not m_num.isdigit():
            return None
        shown = int(m_num)
        main = main_base + '_pct' if (main_base in score.FLAT and m_pct) else main_base
        if (main in score.PERCENT) != m_pct:
            return None

        # 4 substat rows.
        subs, rolls, gains, mod = [], [], [], None
        for y0, y1 in panel.subs:
            name_bgr = c[y0:y1, 52:370]
            val_bgr = c[y0:y1, 370:555]
            n_mask = neutral_mask(name_bgr, min_val=95, max_sat=45)
            v_mask = neutral_mask(val_bgr, min_val=112, max_sat=45)
            if not (n_mask > 80).any() and not (v_mask > 80).any():
                continue
            s_base = self._match_word('sub', n_mask, min_sim=0.50)
            if s_base is None:
                return None
            s_text = _read_spans(self.sub_digits, v_mask, thr=75)
            if not s_text:
                return None
            s_pct = s_text.endswith('%')
            s_num = s_text.removesuffix('%').replace(',', '')
            if not s_num.isdigit():
                return None
            s_stat = s_base + '_pct' if (s_base in score.FLAT and s_pct) else s_base
            if (s_stat in score.PERCENT) != s_pct:
                return None
            o_name = orange_mask(name_bgr)
            o_val = orange_mask(val_bgr)
            roll_n = 1
            gain = 0
            if panel is MODIFY_PANEL or not (o_name > 80).any():
                count, mark, bright = roll_count_ink(c[y0:y1, 52:400 if panel is MODIFY_PANEL else 370])
                if panel is MODIFY_PANEL and mark is not None:
                    if mod is not None or not _match_anchor(bright, self.groups['mod_mark'],
                                                            (mark[0] - 4, 0, mark[1] + 4, y1 - y0), min_score=0.70):
                        return None
                    mod = len(subs)
                    roll_n = 0      # not shown by the game: worked out below
                if count is not None:
                    digit = self.roll_digits.read_char(bright[:, slice(*count[1])])
                    if digit is None:
                        return None
                    roll_n = 1 + int(digit)
            else:
                rt = _read_orange_paren(self.orange_digits, o_name, thr=70, max_gap=1)
                if not rt:
                    return None
                rc = rt.strip('()')
                if not rc.isdigit():
                    return None
                roll_n = 1 + int(rc)
            if (o_val > 80).any():
                gt = _read_orange_paren(self.orange_digits, o_val, thr=70, max_gap=1)
                if not gt or not (gt.startswith('+') or gt.startswith('(+')):
                    return None
                gc = gt.strip('()+%')
                if not gc.isdigit():
                    return None
                gain = int(gc)
            subs.append([s_stat, int(s_num)])
            rolls.append(roll_n)
            gains.append(gain)

        if not subs:
            return None
        if mod is not None and not rolls[mod]:
            rolls[mod] = 1 + score.upgrades_done(rarity, enhance) - sum(n - 1 for i, n in enumerate(rolls) if i != mod)

        # Equipment Score (gold digits only; ignore orange (+12) gain).
        sp = c[slice(*panel.points), 390:555]
        sb, sg, sr = sp[:, :, 0].astype(np.int16), sp[:, :, 1].astype(np.int16), sp[:, :, 2].astype(np.int16)
        s_gold = np.where((sr > 160) & (sg > 155) & (sb < 125), sr, 0).astype(np.uint8)
        s_txt = self.score_digits.read(s_gold)
        if not s_txt or not s_txt.isdigit():
            return None
        points = int(s_txt)

        # Level check.
        level = resolve_level(tens_digit, lv_digit, main, enhance, shown, subs, points)
        if level is None:
            return None

        # Set icon first (all 22 official sets), text fallback.
        set_mask = bright_neutral_mask(c[slice(*panel.set_name), 110:380], min_val=135, max_sat=45)
        icon = c[slice(*panel.set_icon), 50:110]
        if panel is MODIFY_PANEL:
            icon = cv2.resize(icon, (49, 49), interpolation=cv2.INTER_AREA)     # 55 px there, 45 px on Enhance Equipment
        gear_set = (inv.match_set_icon(self.set_icons, icon, min_score=0.68, min_margin=0.08)
                    or self._match_word('set', set_mask, min_sim=0.68, left_anchor=True))

        locked = panel is ENHANCE_PANEL and bool(c[955:1025, 255:355].mean() > 150)
        reading = EnhanceReading(level, rarity, enhance, slot, gear_set, main, shown, subs,
                                 rolls, gains, points, mod, locked, False)
        return reading if reading.valid() else None
