"""Masks everything that could identify either player before a draft picture is sent: the whole image is
filled except the listed boxes."""
from collections import namedtuple

import cv2
import numpy as np

from screens import Frame
from vision import LABEL_BOX, game_band

FILL = (24, 8, 24)

LABEL_PAD = 4
LABEL_PEAK_MIN = {'my_turn': 200, 'opp_turn': 165, 'ban': 200, 'ready': 200}
WHITE_PART, WHITE_MAX_PX = 0.6, 25
EDGE_PART = 0.35
CLOCK = (716, 862, 'c', 90, 172)
CARD_Y = (176, 324, 473, 621, 770)
CARD_H = 134
CARD_RIGHT = (473, 377, 332, 332, 377)
CARD_LEFT = (1103, 1200, 1245, 1245, 1200)
CARD_EDGE_ME, CARD_EDGE_OPP = 16, 1560
PREBANS = (605, 970, 'c', 965, 1055)
VS_TRACE_MAX = 0.45
HEADER_LINES = ((155, 190, 'l'), (570, 605, 'l'), (980, 1015, 'r'), (1400, 1435, 'r'))
HEADER_LINE_Y = 100
HEADER_LINE_MIN = 8

RANK_Y = (54, 95)
RANK_LEFT, RANK_RIGHT = 158, 1427
RANK_START_SLACK = 14
RANK_MAX_W, RANK_SEARCH_W = 225, 245
RANK_WORD_GAP = 5
RANK_INK = 40
RANK_NAME_MIN = 115
RANK_WARM_MIN = 0.08
WORD_INK = 0.3
WORD_LETTER_GAP = 2
WORD_MIN_W = 25
CAPITAL_TOP_Y, FOUR_BAR_Y = (60, 62), 75
LETTER_TOP_INK, FOUR_BAR_INK = 0.25, 0.5
LETTER_TOP_MAX_W, FOUR_BAR_MIN_W = 3.0, 5.2

WIDEST_FULL_SCREEN = 1.82

PREBAN_READY = (740, 838, 'c', 28, 84)
PREBAN_READY_TEXT = (740, 838, 'c', 36, 72)
PREBAN_WINDOW = (112, 1556, 'c', 172, 992)
PREBAN_FIRST_PICK = (1606, 1811, 'c', 796, 860)
PREBAN_WHITE_MAX_PX = 8
PREBAN_TITLE_INK = 60
PREBAN_TITLE_GLOW = 5
PREBAN_BEHIND_TITLE_MAX = 48
PREBAN_TITLE_WHITE_MIN = 230

VS_LOGO = (800, 1185, 'c', 330, 710)
VS_PILLS = ((296, 556, 'l', 970, 1042), (1437, 1697, 'r', 970, 1042))
VS_RANK = (1514, 1876, 'r', 55, 215)
VS_RANK_DIVIDER = (1500, 'r')
VS_RANK_DIVIDER_Y = (85, 180)
VS_RANK_DIVIDER_MIN = 12
VS_UNDER_CARDS = ((195, 660, 'l', 957, 966), (1335, 1800, 'r', 957, 966))
VS_UNDER_MAX = 60

Masked = namedtuple('Masked', 'image screen reason ranks')


class Refused(Exception):
    pass


def open_box(frame, x0, x1, anchor, y0, y1):
    """(rows, cols) of the pixels lying wholly inside a box given in 2000x1070 coordinates."""
    return (slice(int(np.ceil(y0 * frame.scale)), int(y1 * frame.scale)),
            slice(max(0, int(np.ceil(frame.x(x0, anchor)))), min(frame.w, int(frame.x(x1, anchor)))))


def covered(img, windows):
    out = np.empty_like(img)
    out[:] = FILL
    for window in windows:
        out[window] = img[window]
    return out


def middle_columns(img):
    """The VS and pre-ban screens of a wide window are drawn in its middle 16:9 part."""
    h, w = img.shape[:2]
    part = round(h * 16 / 9)
    return img[:, (w - part) // 2:][:, :part]


class Masker:
    def __init__(self, vision, reader):
        self.vision, self.reader = vision, reader

    def mask(self, img):
        """img: BGR client image. Masked.image: new image of the same size, or None if it must not be sent
        (Masked.reason says why). Masked.ranks: {'me': ..., 'opp': ...}, True if that rank text is still visible."""
        try:
            return self._mask(img)
        except Refused as e:
            return Masked(None, None, str(e), None)
        except Exception as e:
            return Masked(None, None, 'error: ' + type(e).__name__, None)

    def _mask(self, img):
        if getattr(img, 'dtype', None) != np.uint8 or img.ndim != 3 or img.shape[2] != 3:
            raise Refused('not a BGR picture')
        canon = self.vision.canon(img)
        if canon is None:
            raise Refused('window size not supported')
        part = game_band(img)
        stage = self.vision.label(canon)[0]
        seen = self.reader.read(canon, stage)
        if seen['screen'] in ('preban', 'vs') and canon.shape[1] / canon.shape[0] > WIDEST_FULL_SCREEN:
            part = middle_columns(part)
            canon = self.vision.canon(part)
            stage = self.vision.label(canon)[0]
            # The boxes may only open where the texts prove that this screen is drawn in the middle.
            if self.reader.read(canon, stage) != seen or (seen['screen'] == 'vs' and not seen['first_pick']):
                raise Refused('wide screen not drawn in the middle')
        masked = self._known_screen(part, canon, stage, seen)
        if part.shape != img.shape:
            whole = covered(img, [])
            y, x = ((a - b) // 2 for a, b in zip(img.shape[:2], part.shape[:2]))
            whole[y:y + part.shape[0], x:x + part.shape[1]] = masked.image
            masked = masked._replace(image=whole)
        return masked

    def _known_screen(self, img, canon, stage, seen):
        if seen['screen'] == 'preban':
            return self._preban(img, canon, seen['first_pick'])
        if seen['screen'] == 'vs':
            return self._vs(img, canon, seen['rank'])
        if stage is not None:
            return self._draft(img, canon, stage)
        raise Refused('screen not known')

    def _draft(self, img, canon, stage):
        frame = Frame(img)
        windows = [open_box(frame, *self._stage_label(canon, stage)), open_box(frame, *CLOCK)]
        self._check_header(canon)
        if self.reader.vs_logo_score(canon) >= VS_TRACE_MAX:
            raise Refused('the VS screen still shows through')
        ranks = {side: self.rank_window(canon, side) for side in ('me', 'opp')}
        windows += [open_box(frame, *window) for window in ranks.values() if window]
        for y, left, right in zip(CARD_Y, CARD_LEFT, CARD_RIGHT):
            windows.append(open_box(frame, CARD_EDGE_ME, right, 'l', y, y + CARD_H))
            windows.append(open_box(frame, left, CARD_EDGE_OPP, 'r', y, y + CARD_H))
        if stage in ('my_turn', 'opp_turn'):
            windows.append(open_box(frame, *PREBANS))
        return Masked(covered(img, windows), stage, None, {side: window is not None for side, window in ranks.items()})

    def _stage_label(self, canon, stage):
        """No padding on a side where other text touches; refuses if a name or a flash covers the label."""
        frame = Frame(canon)
        rows, columns = frame.box(*LABEL_BOX[:2], 'c', *LABEL_BOX[2:])
        area, template = canon[rows, columns], self.vision.labels[stage]
        h, w = template.shape
        x, y = cv2.minMaxLoc(cv2.matchTemplate(cv2.cvtColor(area, cv2.COLOR_BGR2GRAY), template, cv2.TM_CCOEFF_NORMED))[3]
        text = area[y:y + h, x:x + w]
        peak = float(np.percentile(text.max(axis=2), 99))
        if peak < LABEL_PEAK_MIN[stage]:
            raise Refused('something covers the board')
        left, right = columns.start + x, columns.start + x + w

        def whiteness(x0, x1):
            return float(canon[rows, x0:x1].min(axis=2).max()) / peak

        if ((text.min(axis=2) > WHITE_PART * peak).sum() > WHITE_MAX_PX
                or max(whiteness(left, left + 2), whiteness(right - 2, right)) > WHITE_PART):
            raise Refused('white text or flash in the turn text')
        pad = int(np.ceil(LABEL_PAD * frame.scale)) + 1
        x0 = LABEL_BOX[0] + (left - frame.x(LABEL_BOX[0], 'c')) / frame.scale
        x1 = x0 + w / frame.scale
        y0 = (rows.start + y) / frame.scale
        return (x0 - LABEL_PAD * (whiteness(left - pad, left) <= EDGE_PART),
                x1 + LABEL_PAD * (whiteness(right, right + pad) <= EDGE_PART), 'c',
                y0 - LABEL_PAD, y0 + h / frame.scale + LABEL_PAD)

    @staticmethod
    def _check_header(canon):
        """The two thin lines under the names must be in place, or the kept boxes may slide onto a name."""
        frame = Frame(canon)
        y = round(HEADER_LINE_Y * frame.scale)
        for x0, x1, anchor in HEADER_LINES:
            rows = canon[y - 8:y + 9, round(frame.x(x0, anchor)):round(frame.x(x1, anchor))].mean(axis=(1, 2))
            if rows[7:10].max() - np.median(rows) < HEADER_LINE_MIN:
                raise Refused('header not where expected')

    def rank_window(self, canon, side):
        """Returns (x0, x1, anchor, y0, y1); None if not separable from the name or it may be a rank number."""
        frame = Frame(canon)
        rows = slice(round(RANK_Y[0] * frame.scale), round(RANK_Y[1] * frame.scale))
        reach = round(RANK_SEARCH_W * frame.scale)
        if side == 'me':
            start = round(frame.x(RANK_LEFT, 'l'))
            strip = canon[rows, start:start + reach]
        else:
            start = round(frame.x(RANK_RIGHT, 'r'))
            strip = canon[rows, start - reach:start][:, ::-1]
        ink = np.flatnonzero(strip.max(axis=(0, 2)) > RANK_INK)
        if not len(ink) or ink[0] > RANK_START_SLACK * frame.scale:
            return None
        gaps = np.flatnonzero(np.diff(ink) > RANK_WORD_GAP)
        width = int(ink[gaps[0] if len(gaps) else -1]) + 3
        strip = strip[:, :width + 1]
        if width > RANK_MAX_W * frame.scale or strip.min(axis=2).max() > RANK_NAME_MIN:
            return None
        bright = strip[strip.max(axis=2) > 0.7 * strip.max()].astype(np.float32)
        blue, _, red = bright.mean(axis=0)
        if red - blue < RANK_WARM_MIN * red:
            return None
        if self.reader.header_rank(canon, side) is None and self._may_hold_number(strip if side == 'me' else strip[:, ::-1]):
            return None
        width /= frame.scale
        return (RANK_LEFT, RANK_LEFT + width, 'l', *RANK_Y) if side == 'me' else (RANK_RIGHT - width, RANK_RIGHT, 'r', *RANK_Y)

    @staticmethod
    def _may_hold_number(strip):
        """Unknown rank text with a space, too short, a wide glyph at the top after the first letter, or the low bar
        of a 4."""
        ink = strip.max(axis=2).astype(np.float32)
        columns = ink.max(axis=0)
        peak = np.percentile(columns[columns > WORD_INK * columns.max()], 80)
        word = np.flatnonzero(columns > WORD_INK * peak)
        if word[-1] - word[0] < WORD_MIN_W or np.diff(word).max() > WORD_LETTER_GAP + 1:
            return True

        def strokes(y, limit):
            row = ink[round((y - RANK_Y[0]) * len(ink) / (RANK_Y[1] - RANK_Y[0]))] / peak
            on = np.flatnonzero(row > limit)
            return [float(row[stroke].sum()) for stroke in np.split(on, np.flatnonzero(np.diff(on) > 1) + 1)]

        return (any(width > LETTER_TOP_MAX_W for y in CAPITAL_TOP_Y for width in strokes(y, LETTER_TOP_INK)[1:])
                or any(width > FOUR_BAR_MIN_W for width in strokes(FOUR_BAR_Y, FOUR_BAR_INK)))

    def _preban(self, img, canon, first_pick):
        """The right column still shows the hero list faintly, so it is masked."""
        frame = Frame(img)
        ready = canon[open_box(Frame(canon), *PREBAN_READY_TEXT)]
        if (ready.min(axis=2) > WHITE_PART * np.percentile(ready.max(axis=2), 99)).sum() > PREBAN_WHITE_MAX_PX:
            raise Refused('white text in the turn text')
        title = self.reader.preban_title_box(canon)
        near_letters = self._title_letters(canon[title])
        zoom = frame.h / canon.shape[0]
        title = tuple(slice(int(part.start * zoom), int(np.ceil(part.stop * zoom))) for part in title)
        windows = [PREBAN_READY, PREBAN_WINDOW] + ([PREBAN_FIRST_PICK] if first_pick else [])
        out = covered(img, [open_box(frame, *window) for window in windows] + [title])
        text = img[title]
        near_letters = cv2.resize(near_letters, text.shape[1::-1], interpolation=cv2.INTER_NEAREST)
        out[title][(text.max(axis=2) < PREBAN_TITLE_INK) | (near_letters == 0)] = FILL
        return Masked(out, 'preban', None, {'me': False, 'opp': False})

    def _title_letters(self, text):
        """Refuses until the window is fully shown: the clan name and server behind it would still be visible."""
        letters = cv2.dilate(self.reader.templates['preban_title'], np.ones((PREBAN_TITLE_GLOW, PREBAN_TITLE_GLOW), np.uint8))
        near = (letters >= PREBAN_TITLE_INK).astype(np.uint8)
        if (np.percentile(text.min(axis=2), 99) < PREBAN_TITLE_WHITE_MIN
                or text.max(axis=2)[near == 0].max() > PREBAN_BEHIND_TITLE_MAX):
            raise Refused('pre-ban window still moving')
        return near

    def _vs(self, img, canon, rank):
        """The opponent rank is kept only when read: an unknown rank may carry a rank number."""
        frame, small = Frame(img), Frame(canon)
        for box in VS_UNDER_CARDS:
            if canon[open_box(small, *box)].max(axis=2).mean() > VS_UNDER_MAX:
                raise Refused('VS screen still moving')
        windows = [VS_LOGO, *VS_PILLS]
        rank_seen = rank is not None and self._rank_divider_in_place(canon)
        if rank_seen:
            windows.append(VS_RANK)
        return Masked(covered(img, [open_box(frame, *window) for window in windows]), 'vs', None, {'me': False, 'opp': rank_seen})

    @staticmethod
    def _rank_divider_in_place(canon):
        frame = Frame(canon)
        at = round(frame.x(*VS_RANK_DIVIDER))
        y0, y1 = (round(y * frame.scale) for y in VS_RANK_DIVIDER_Y)
        columns = canon[y0:y1, at - 7:at + 8].mean(axis=(0, 2))
        return bool(columns[5:10].max() - np.median(columns) >= VS_RANK_DIVIDER_MIN)
