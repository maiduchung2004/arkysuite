"""Read-only inventory checks. Coordinates refer to the 960 x 540 frame of a 16:9 picture."""
import os
import sys
import time
from pathlib import Path
from typing import NamedTuple

import cv2
import numpy as np

import score

_SHARED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared')
if _SHARED not in sys.path:
    sys.path.append(_SHARED)
from base_frame import BASE_H, MAX_CONTENT_W   # noqa: E402


class Reading(NamedTuple):
    level: int
    rarity: str
    enhance: int
    slot: str
    gear_set: str | None
    main: str
    shown: int
    subs: list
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
                or self.level == score.REFORGED_LEVEL and self.enhance != score.MAX_ENHANCE
                or len(self.subs) != score.expected_subs(self.rarity, self.enhance)
                or self.mod is not None and self.mod not in range(len(self.subs))):
            return False
        seen = {self.main}
        for stat, value in self.subs:
            if (stat not in score.STATS or stat in seen or not score.slot_sub_valid(self.slot, stat)
                    or type(value) is not int or value <= 0):
                return False
            seen.add(stat)
        return (score.main_shown(self.main, self.level, self.enhance) == self.shown
                and score.game_score(self.main, self.subs, self.level, self.enhance) == self.points)


def content_width(w, h):
    """Width of the 16:9 picture inside a w x h one. One row missing by rounding still counts as 16:9."""
    return w if h >= w * 9 / 16 - 1 else h * 16 / 9


def contents(frame):
    """Yields the 16:9 cuts that can hold the item panel: the centre, then the right edge of the area the game draws (a
    wide screen can anchor the panel to either). Each also 1 px off, because the glyph reader needs the exact pixel and
    the place is rounded. A 16:9 picture comes back as it is."""
    h, w = frame.shape[:2]
    if abs(h - w * 9 / 16) <= 1:
        yield frame
        return
    tall = h > w * 9 / 16
    spare = h - round(w * 9 / 16) if tall else w - round(h * 16 / 9)
    bar = 0 if tall else max(0, round((w - MAX_CONTENT_W * h / BASE_H) / 2))
    places = (spare // 2,) if tall else (spare // 2, spare - bar)
    for start in dict.fromkeys(min(max(place + off, 0), spare) for place in places for off in (0, -1, 1)):
        yield frame[start:start + h - spare] if tall else frame[:, start:start + w - spare]


def canon(frame):
    h, w = frame.shape[:2]
    if w < 960 or abs(h - w * 9 / 16) > 1:
        return None
    scale = w / 960
    return cv2.warpAffine(frame, np.float32([[scale, 0, 0], [0, scale, 0]]), (960, 540),
                          flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)


def gold(frame):
    return cv2.inRange(frame, (0, 140, 165), (130, 255, 255))


def locate(frame, label):
    base = canon(frame)
    if base is None:
        return None
    mask = gold(base)
    matches = cv2.matchTemplate(mask[275:410, 650:790], label, cv2.TM_CCOEFF_NORMED)
    _, confidence, _, (x, y) = cv2.minMaxLoc(matches)
    x += 650
    y += 275
    # Lowest label match was 0.863. The main row's lower edge drops 8-9 red levels.
    if confidence < .80 or not mask[y:y+16, x+210:x+255].any():
        return None
    red = base[200:y, x:x+250, 2].astype(np.int16)
    lines = np.flatnonzero(np.median(red[:-1] - red[1:], axis=1) >= 6)
    candidates = [int(i + 201) for i in lines if 15 <= y - (i + 201) <= 90]
    if len(candidates) != 1:
        return None
    return x, candidates[0], y


def read_pair(window, read):
    if not window.find() or window.count != 1 or window.minimized():
        return None
    first = window.capture_client()
    if first is None:
        return None
    time.sleep(.15)
    second = window.capture_client()
    if second is None or first.shape != second.shape:
        return None
    result = read(first)
    if result is not None and result.valid() and result == read(second):
        return result
    return None


UNCHANGED = 'read_unchanged'


def frame_thumb(frame):
    """Downscale a BGR frame to a 160x90 grayscale thumbnail for cheap Auto-read change detection."""
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
    return cv2.resize(gray, (160, 90), interpolation=cv2.INTER_AREA)


def frames_same(a, b, *, tol=12, max_changed=6):
    """Return True when two thumbnails differ by at most `max_changed` pixels above `tol` intensity."""
    if a is None or b is None or a.shape != b.shape:
        return False
    diff = np.abs(a.astype(np.int16) - b.astype(np.int16))
    return int((diff > tol).sum()) <= max_changed


def capture_pair(window, *, min_width=960, small_key='read_small', prev_thumb=None):
    """Capture two frames ~150 ms apart from Steam or BlueStacks. Returns (first, second) or an i18n error key.
    When `prev_thumb` is a 1-item list `[thumb]`, skips the second capture and returns `UNCHANGED` if unchanged."""
    is_steam = hasattr(window, 'count')
    if is_steam:
        if not window.find() or window.count != 1 or window.minimized():
            return 'read_window'
        if content_width(*window.client_size()) < min_width:
            return small_key
        grab = window.capture if hasattr(window, 'capture') else window.capture_client
    else:
        if not window.find():
            return window.waiting() if hasattr(window, 'waiting') else 'read_emu_wait'
        grab = window.capture
    first = grab()
    if first is None:
        if is_steam:
            return 'read_failed'
        return window.waiting() if hasattr(window, 'waiting') else 'read_emu_wait'
    if content_width(first.shape[1], first.shape[0]) < min_width:
        return small_key
    if prev_thumb is not None:
        thumb = frame_thumb(first)
        if prev_thumb[0] is not None and frames_same(prev_thumb[0], thumb):
            return UNCHANGED
        prev_thumb[0] = thumb
    time.sleep(.15)
    second = grab()
    if second is None or first.shape != second.shape:
        return 'read_failed'
    return first, second


MODEL = Path(__file__).with_name('inventory.npz')


def regions(frame, label):
    anchor = locate(frame, label)
    if anchor is None:
        return None
    x, line, y = anchor
    scale = frame.shape[1] / 1374
    matrix = np.float32([[scale, 0, (x - 664) * frame.shape[1] / 960],
                         [0, scale, (line - 271) * frame.shape[1] / 960]])
    a = cv2.warpAffine(frame, matrix, (1374, 773), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
    points = 518 + round((y - line - 85) * 1374 / 960)
    red = a[:, :, 2]
    white = a.min(axis=2)
    title = a[184:228, 1043:1194]
    color = title.max(axis=2)
    header = np.where((color > 135) & (title.min(axis=2) < 155), color, 0).astype(np.uint8)
    return {
        'title': header, 'level': gold(a[193:212, 951:979]),
        'enhance': np.where(white[183:201, 1003:1037] > 200, white[183:201, 1003:1037], 0),
        'locked': white[181:202, 1259:1302], 'equipped': white[714:743, 957:1044],
        'set': white[596:623, 984:1170],
        'set_icon': a[586:634, 940:988],
        'names': [white[354:380, 944:1200]] + [white[r-11:r+12, 944:1200] for r in (410, 434, 458, 482)],
        'numbers': [red[354:380, 1200:1315]] + [red[r-11:r+12, 1200:1315] for r in (410, 434, 458, 482)]
                   + [red[points-12:points+13, 1200:1315]],
    }


def spans(raw):
    ink = (raw > 125).any(axis=0)
    boxes = []
    for left, right in np.flatnonzero(np.diff(np.r_[False, ink, False])).reshape(-1, 2):
        # Bold main digits can touch (40 in 540). A percent sign is at most 20 px.
        if 22 <= right - left <= 26:
            boxes.append((left, left + 13))
            left += 13
        boxes.append((left, right))
    return boxes


def feature(raw):
    x, y, w, h = cv2.boundingRect((raw > 125).astype(np.uint8))
    if not w:
        return None
    return cv2.resize(raw[y:y+h, x:x+w], (16, 22)).astype(np.float32) / 255


class GlyphReader:
    def __init__(self, templates):
        self.templates = templates
        self.features = np.stack([feature(raw) for _, raw in templates])

    def read(self, raw):
        # The nearest-neighbour pass splits on empty columns. The sliding pass uses no splits.
        chars = []
        for left, right in spans(raw):
            f = feature(raw[:, left:right])
            distances = np.mean((self.features - f) ** 2, axis=(1, 2))
            index = int(np.argmin(distances))
            if distances[index] > .045:
                return None
            chars.append(self.templates[index][0])
        if not chars:
            return None
        padded = cv2.copyMakeBorder(raw, 4, 4, 3, 3, cv2.BORDER_CONSTANT)
        start = 0
        for expected in chars:
            ink = np.flatnonzero((padded[:, start:] > 125).any(axis=0))
            if not len(ink):
                return None
            left = start + int(ink[0])
            matches = []
            for key, template in self.templates:
                w = template.shape[1]
                area = padded[:, left-1:left+w+1]
                if area.shape[1] >= w:
                    _, value, _, (offset, _) = cv2.minMaxLoc(cv2.matchTemplate(area, template, cv2.TM_CCORR_NORMED))
                    matches.append((value, key, left - 1 + offset + w))
            confidence, key, start = max(matches, default=(0, '', 0))
            if confidence < .91 or key != expected:
                return None
        return ''.join(chars) if not (padded[:, start:] > 125).any() else None


def split_title_words(header):
    """Split the title box into [(x0, y0, x1, y1, crop), ...] in reading order."""
    mask = header > 135
    row_ink = mask.sum(axis=1) >= 3
    runs = np.flatnonzero(np.diff(np.r_[False, row_ink, False])).reshape(-1, 2)
    lines = [(int(r0), int(r1)) for r0, r1 in runs if r1 - r0 >= 10]
    split_lines = []
    for r0, r1 in lines:
        # Two header lines can touch on a descender (e.g. Epic Weapon).
        if r1 - r0 >= 30:
            band_sum = header[r0 + 12:r1 - 12].sum(axis=1)
            cut = r0 + 12 + int(np.argmin(band_sum))
            split_lines.append((r0, cut))
            split_lines.append((cut + 1, r1))
        else:
            split_lines.append((r0, r1))
    words = []
    for r0, r1 in split_lines:
        band = header[r0:r1]
        col = (band > 135).any(axis=0)
        dil = cv2.dilate(col.astype(np.uint8)[None, :], np.ones((1, 4), np.uint8))[0] > 0
        for c0, c1 in np.flatnonzero(np.diff(np.r_[False, dil, False])).reshape(-1, 2):
            if c1 - c0 < 12:
                continue
            sub = band[:, c0:c1]
            sy = np.flatnonzero((sub > 135).any(axis=1))
            sx = np.flatnonzero((sub > 135).any(axis=0))
            if not len(sy) or not len(sx):
                continue
            y0, y1 = r0 + int(sy[0]), r0 + int(sy[-1]) + 1
            x0, x1 = int(c0 + sx[0]), int(c0 + sx[-1]) + 1
            words.append((x0, y0, x1, y1, header[y0:y1, x0:x1]))
    return words


def scale_glyph_for_badge(raw):
    """Downscale a stat glyph to the 12 px badge digit height with matching threshold."""
    h, w = raw.shape
    nw = max(3, round(w * 12 / h))
    scaled = cv2.resize(raw, (nw, 12), interpolation=cv2.INTER_AREA)
    scaled = np.clip(scaled.astype(np.float32) * (255.0 / max(int(scaled.max()), 1)), 0, 255).astype(np.uint8)
    return np.where(scaled > 170, scaled, 0).astype(np.uint8)


class BadgeReader:
    """Two-pass reader for the small +N enhancement badge (native + scaled glyph digits)."""

    def __init__(self, templates):
        self.templates = templates
        self.features = np.stack([feature(raw) for _, raw in templates])

    def read(self, raw):
        boxes = spans(raw)
        if not boxes:
            return None
        chars = []
        for left, right in boxes:
            cell = raw[:, left:right]
            f = feature(cell)
            if f is None:
                return None
            distances = np.mean((self.features - f) ** 2, axis=(1, 2))
            index = int(np.argmin(distances))
            if distances[index] > .09:
                return None
            expected = self.templates[index][0]
            _, y0, _, ch = cv2.boundingRect((cell > 125).astype(np.uint8))
            pad = cv2.copyMakeBorder(cell[y0:y0 + ch], 4, 4, 4, 4, cv2.BORDER_CONSTANT)
            best_cc, best_key = -1.0, ''
            for key, template in self.templates:
                # 1 px border prevents narrow '1' from matching inside wide digits like '5'.
                tp = cv2.copyMakeBorder(template, 1, 1, 1, 1, cv2.BORDER_CONSTANT)
                if pad.shape[0] >= tp.shape[0] and pad.shape[1] >= tp.shape[1]:
                    val = float(cv2.matchTemplate(pad, tp, cv2.TM_CCOEFF_NORMED).max())
                    if val > best_cc:
                        best_cc, best_key = val, key
            if best_cc < .68 or best_key != expected:
                return None
            chars.append(expected)
        return ''.join(chars)


def match_set_icon(templates, patch, min_score=0.65, min_margin=0.08):
    """Masked BGR template matching for official 22-set shield icons."""
    if not templates or patch is None or patch.ndim != 3:
        return None
    best = {}
    for name, bgr, mask in templates:
        if patch.shape[0] < bgr.shape[0] or patch.shape[1] < bgr.shape[1]:
            continue
        mask3 = cv2.merge([mask, mask, mask])
        sim = float(cv2.matchTemplate(patch, bgr, cv2.TM_CCOEFF_NORMED, mask=mask3).max())
        if sim > best.get(name, -1.0):
            best[name] = sim
    if not best:
        return None
    ranked = sorted(best.items(), key=lambda kv: kv[1], reverse=True)
    if ranked[0][1] < min_score:
        return None
    if len(ranked) > 1 and ranked[0][1] - ranked[1][1] < min_margin:
        return None
    return ranked[0][0]


class Reader:
    def __init__(self, path=MODEL):
        self.groups = {}
        with np.load(path) as data:
            self.label = data['label']
            for name in data.files:
                if name != 'label':
                    group, key, _ = name.split(':')
                    self.groups.setdefault(group, []).append((key, data[name]))
        self.digits = GlyphReader(self.groups['glyph'])
        self.badge = BadgeReader(self.groups['badge'])
        masks = dict(self.groups.get('set_icon_mask', ()))
        self.set_icons = [(k, bgr, masks[k]) for k, bgr in self.groups.get('set_icon_bgr', ()) if k in masks]

    def match(self, group, raw):
        scores = {}
        for key, template in self.groups[group]:
            sim = float(cv2.matchTemplate(raw, template, cv2.TM_CCOEFF_NORMED)[0, 0])
            scores[key] = max(scores.get(key, -1), sim)
        best, second = (sorted(scores.values(), reverse=True) + [-1])[:2]
        if best >= .85 and best - second > .035:
            return max(scores, key=scores.get)
        return None

    def match_word(self, group, header):
        padded = cv2.copyMakeBorder(header, 4, 4, 4, 4, cv2.BORDER_CONSTANT)
        hits = {}
        for key, template in self.groups[group]:
            if padded.shape[0] < template.shape[0] or padded.shape[1] < template.shape[1]:
                continue
            _, sim, _, (mx, my) = cv2.minMaxLoc(cv2.matchTemplate(padded, template, cv2.TM_CCOEFF_NORMED))
            if key not in hits or sim > hits[key][0]:
                hits[key] = (float(sim), my, mx)
        if not hits:
            return None
        ordered = sorted(hits.items(), key=lambda kv: kv[1][0], reverse=True)
        best_key, (best, by, bx) = ordered[0]
        second = ordered[1][1][0] if len(ordered) > 1 else -1.0
        if best >= .70 and best - second >= .10:
            return best_key, by, bx
        return None

    def read(self, frame):
        return next((result for cut in contents(frame) if (result := self._read(cut)) is not None), None)

    def _read(self, frame):
        fields = regions(frame, self.label)
        if fields is None:
            return None
        rarity_hit = self.match_word('rarity', fields['title'])
        slot_hit = self.match_word('slot', fields['title'])
        if rarity_hit is None or slot_hit is None:
            return None
        rarity, r_y, r_x = rarity_hit
        slot, s_y, s_x = slot_hit
        if not (r_y < s_y - 10 or (abs(r_y - s_y) <= 10 and r_x < s_x)):
            return None
        level = self.match('level', fields['level'])
        locked = self.match('locked', fields['locked'])
        if level is None or locked is None or not level.isdigit() or int(level) not in score.LEVELS:
            return None
        gear_set = match_set_icon(self.set_icons, fields['set_icon']) or self.match('set', fields['set'])
        badge = fields['enhance']
        enhance = self.badge.read(badge) if badge.any() else '+0'
        if not enhance or not enhance.startswith('+') or not enhance[1:].isdigit():
            return None
        plus = int(enhance)
        count = score.expected_subs(rarity, plus)
        rows = []
        mod = None
        for i, (name, number) in enumerate(zip(fields['names'], fields['numbers'])):
            if i > count:
                if (name > 125).any() or (number > 125).any():
                    return None
                continue
            if i:
                confidence, start = max((v, pt[0]) for _, icon in self.groups['mod']
                                        for _, v, _, pt in [cv2.minMaxLoc(cv2.matchTemplate(
                                            name, icon, cv2.TM_CCOEFF_NORMED))])
                if confidence > .78:
                    if mod is not None or (name[:, start+19:] > 95).any():
                        return None
                    mod = i - 1
                    name = name.copy()
                    name[:, start:] = 0
            base = self.match('sub' if i else 'main', name)
            text = self.digits.read(number)
            if not base or not text or not text.removesuffix('%').isdigit():
                return None
            stat = base + '_pct' if base in score.FLAT and text.endswith('%') else base
            if (stat in score.PERCENT) != text.endswith('%'):
                return None
            rows.append([stat, int(text.removesuffix('%'))])
        points = self.digits.read(fields['numbers'][-1])
        if not points or not points.isdigit():
            return None
        result = Reading(int(level), rarity, plus, slot, gear_set, *rows[0], rows[1:], int(points),
                         mod, locked == 'True', bool(fields['equipped'].max() > 190))
        return result if result.valid() else None
