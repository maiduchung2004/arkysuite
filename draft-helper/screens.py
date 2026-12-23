"""Đọc màn VS, cửa sổ chọn pre-ban và bảng draft còn trống từ ảnh của DraftVision.canon: nhãn First Pick, hạng đối thủ."""
import os

import cv2
import numpy as np

from vision import LABEL_DIR, REF_H, REF_W, side_bar

TEMPLATES = ('vs_logo', 'pill_vs', 'preban_title', 'preban_time', 'pill_preban', 'rank_silver', 'rank_master', 'rank_placement')
RANKS = ('silver', 'master', 'placement')
SLACK, WIDE_SLACK, RANK_SLACK = 6, 10, 4
TEXT_PEAK_MIN = 40

VS_LOGO = (1012, 498)
VS_LOGO_MIN = 0.72
VS_GAPS = ((735, 815, 'c'), (1190, 1268, 'c'), (18, 160, 'l'), (1836, 1980, 'r'))
VS_GAP_Y = (267, 712)
VS_GAP_MAX = 35
VS_PILL = {'me': (475, 1008, 'l'), 'opp': (1518, 1008, 'r')}
VS_RANK = (1583, 125, 'r')

PREBAN_TITLE = (351, 134, 'l')
PREBAN_TIME = (1474, 863, 'r')
PREBAN_PILL = (1708, 823, 'r')
PREBAN_TEXT_MIN = 0.80
PILL_MIN = 0.90

SLOT_X = ((60, 190, 'l'), (1390, 1520, 'r'))
SLOT_Y = ((196, 286), (344, 434), (493, 583), (641, 731), (790, 880))
EMPTY_SLOT_COLOUR_MAX = 12

HEADER_RANK = {'me': (158, 'l'), 'opp': (1427, 'r')}
HEADER_RANK_Y = 72
RANK_MIN = 0.85
RANK_MAX_PX = 170
RANK_WIDTH_SLACK = 3
RANK_NAME_GAP = 6
RANK_CONTRAST, RANK_CONTRAST_MIN = 0.35, 25

EQUAL_READS = 2
LOBBY_KEPT = 45.0
VS_AWAY_MAX = 5.0
NOTHING = {'screen': None, 'first_pick': None, 'rank': None}


class Frame:
    """Đổi toạ độ khung 2000x1070 (neo 'l' mép trái, 'c' giữa, 'r' mép phải) sang điểm ảnh của một ảnh."""

    def __init__(self, img):
        self.h, self.w = img.shape[:2]
        self.scale = self.h / REF_H
        self.bar = side_bar(self.w, self.h)

    def x(self, x, anchor):
        if anchor == 'c':
            return self.w / 2 + (x - REF_W / 2) * self.scale
        return self.bar + x * self.scale if anchor == 'l' else self.w - self.bar - (REF_W - x) * self.scale

    def box(self, x0, x1, anchor, y0, y1):
        return (slice(round(y0 * self.scale), round(y1 * self.scale)),
                slice(round(self.x(x0, anchor)), round(self.x(x1, anchor))))

    def centred_and_edge(self, x, y, edge):
        """Hai chỗ có thể của một điểm: cả màn neo giữa, hoặc neo mép `edge`. Cửa sổ 16:9 thì trùng nhau."""
        spare = (REF_W - REF_H * 16 / 9) / 2
        return [(self.x(x, 'c'), y * self.scale), (self.x(x - spare if edge == 'l' else x + spare, edge), y * self.scale)]


class Steady:
    """Một giá trị chỉ được nhận sau EQUAL_READS lần đọc liền nhau giống nhau. Lần đọc không chắc (None) không xoá giá trị đã nhận."""

    def __init__(self):
        self.value, self._last, self._run = None, None, 0

    def feed(self, value):
        self._run = self._run + 1 if value == self._last else 1
        self._last = value
        if value is not None and self._run >= EQUAL_READS:
            self.value = value


class Lobby:
    """Trận sắp draft: từ màn VS tới trước khi bàn draft có tướng. screen: màn thấy gần nhất; first_pick, rank: điều đã đọc chắc."""

    def __init__(self, t, screen):
        self.last, self.screen = t, screen
        self.first_pick = self.rank = None


class LobbyWatch:
    """feed(t, seen) sau mỗi lần đọc; seen: ScreenReader.read, hoặc NOTHING khi không có ảnh. lobby: trận sắp draft đang nhớ; quên sau
    LOBBY_KEPT giây không thấy lại màn nào của nó, và khi có màn VS của trận khác (đã qua màn khác, hoặc mất màn VS quá VS_AWAY_MAX giây)."""

    def __init__(self):
        self.lobby = None
        self._first, self._rank = Steady(), Steady()

    def feed(self, t, seen):
        lobby, screen = self.lobby, seen['screen']
        if lobby and t - lobby.last > LOBBY_KEPT:
            lobby = self.lobby = None
            self._first, self._rank = Steady(), Steady()
        if screen and (lobby is None or (screen == 'vs' and (lobby.screen != 'vs' or t - lobby.last > VS_AWAY_MAX))):
            lobby = self.lobby = Lobby(t, screen)
            self._first, self._rank = Steady(), Steady()
        self._first.feed(seen['first_pick'])
        self._rank.feed(seen['rank'])
        if screen:
            lobby.last, lobby.screen = t, screen
        if lobby:
            lobby.first_pick, lobby.rank = self._first.value, self._rank.value

    def started(self, draft):
        """Draft vừa bắt đầu: nhận điều đã đọc ở trận sắp draft; không có trận nào như vậy thì đọc hạng lại từ đầu."""
        if self.lobby:
            draft.label_first, draft.rank = self.lobby.first_pick, self.lobby.rank
        else:
            self._rank = Steady()
        self.lobby = None

    def follow(self, draft):
        """Đọc hạng tiếp trong lúc draft."""
        if self.lobby is None and self._rank.value:
            draft.rank = self._rank.value


class ScreenReader:
    def __init__(self):
        self.templates = {name: cv2.imdecode(np.fromfile(os.path.join(LABEL_DIR, name + '.png'), np.uint8), cv2.IMREAD_GRAYSCALE)
                          for name in TEMPLATES}

    def read(self, canon, stage):
        """stage: DraftVision.label(canon)[0]. Trả về dict: screen 'vs' | 'preban' | 'empty_board' | None; first_pick 'me' | 'opp' |
        None (không thấy nhãn); rank của đối thủ, một tên trong RANKS hoặc None (không chắc)."""
        out = dict(NOTHING)
        if stage in (None, 'ready') and self._is_preban(canon):
            out.update(screen='preban', first_pick=self._preban_first_pick(canon))
        elif stage is not None:
            out['rank'] = self.header_rank(canon)
            if stage == 'ready' and self._is_empty_board(canon):
                out['screen'] = 'empty_board'
        elif self._is_vs(canon):
            out.update(screen='vs', first_pick=self._vs_first_pick(canon), rank=self._vs_rank(canon))
        return out

    def header_rank(self, canon, side='opp'):
        """Hạng cạnh tên ở đầu bảng draft; None nếu không khớp trọn chữ với một mẫu."""
        frame = Frame(canon)
        x, anchor = HEADER_RANK[side]
        towards_name = 0.5 if side == 'me' else -0.5
        return self._rank(canon, lambda width: [(frame.x(x, anchor) + towards_name * width, HEADER_RANK_Y * frame.scale)],
                          rightwards=side == 'me', leftwards=side == 'opp')

    def vs_logo_score(self, canon):
        frame = Frame(canon)
        x, y = VS_LOGO
        return self._match(canon[..., 2], 'vs_logo', [(frame.x(x, 'c'), y * frame.scale)], WIDE_SLACK)[0]

    def preban_title_box(self, canon):
        """(hàng, cột) của dòng "Select Pre-Ban Hero" trên canon; None nếu không thấy."""
        score, at = self._match(canon, 'preban_title', Frame(canon).centred_and_edge(*PREBAN_TITLE), SLACK)
        if score < PREBAN_TEXT_MIN:
            return None
        h, w = self.templates['preban_title'].shape
        return slice(at[1], at[1] + h), slice(at[0], at[0] + w)

    def _match(self, plane, name, centres, slack):
        """(điểm, góc trên trái) của mẫu khớp nhất quanh các tâm; plane: ảnh BGR hoặc một kênh."""
        template = self.templates[name]
        h, w = template.shape
        best = 0.0, None
        for x0, y0 in dict.fromkeys((max(0, round(x - w / 2) - slack), max(0, round(y - h / 2) - slack)) for x, y in centres):
            area = plane[y0:y0 + h + 2 * slack, x0:x0 + w + 2 * slack]
            if area.shape[0] < h or area.shape[1] < w:
                continue
            if area.ndim == 3:
                area = cv2.cvtColor(area, cv2.COLOR_BGR2GRAY)
            if area.max() < TEXT_PEAK_MIN:
                continue
            _, score, _, at = cv2.minMaxLoc(cv2.matchTemplate(area, template, cv2.TM_CCOEFF_NORMED))
            if np.isfinite(score) and score > best[0]:
                best = float(score), (x0 + at[0], y0 + at[1])
        return best

    def _is_preban(self, canon):
        return (self.preban_title_box(canon) is not None
                and self._match(canon, 'preban_time', Frame(canon).centred_and_edge(*PREBAN_TIME), SLACK)[0] >= PREBAN_TEXT_MIN)

    def _is_vs(self, canon):
        frame = Frame(canon)
        dark = all(cv2.cvtColor(canon[frame.box(*gap, *VS_GAP_Y)], cv2.COLOR_BGR2GRAY).mean() <= VS_GAP_MAX for gap in VS_GAPS)
        return dark and self.vs_logo_score(canon) >= VS_LOGO_MIN

    @staticmethod
    def _is_empty_board(canon):
        frame = Frame(canon)
        for slot_x in SLOT_X:
            for slot_y in SLOT_Y:
                slot = canon[frame.box(*slot_x, *slot_y)]
                if cv2.subtract(slot.max(axis=2), slot.min(axis=2)).mean() > EMPTY_SLOT_COLOUR_MAX:
                    return False
        return True

    def _vs_first_pick(self, canon):
        frame = Frame(canon)
        seen = [side for side, place in VS_PILL.items()
                if self._match(canon, 'pill_vs', frame.centred_and_edge(*place), WIDE_SLACK)[0] >= PILL_MIN]
        return seen[0] if len(seen) == 1 else None

    def _preban_first_pick(self, canon):
        score = self._match(canon, 'pill_preban', Frame(canon).centred_and_edge(*PREBAN_PILL), SLACK)[0]
        return 'me' if score >= PILL_MIN else None

    def _vs_rank(self, canon):
        return self._rank(canon, lambda width: Frame(canon).centred_and_edge(*VS_RANK), rightwards=True, leftwards=True)

    def _rank(self, canon, centres_of, rightwards, leftwards):
        """rightwards / leftwards: phía phải kiểm tra không còn chữ nào nối với mẫu (tên dài hơn, số thứ hạng)."""
        for rank in RANKS:
            name = 'rank_' + rank
            template = self.templates[name]
            h, w = template.shape
            score, at = self._match(canon, name, centres_of(w), RANK_SLACK)
            if score < RANK_MIN:
                continue
            x, y = at
            row = cv2.cvtColor(canon[y:y + h], cv2.COLOR_BGR2GRAY)
            pairs = []
            if rightwards:
                pairs.append((row[:, x:x + RANK_MAX_PX], template))
            if leftwards:
                pairs.append((row[:, max(0, x + w - RANK_MAX_PX):x + w][:, ::-1], template[:, ::-1]))
            if all(abs(self._text_width(text, w) - self._text_width(label, w)) <= RANK_WIDTH_SLACK for text, label in pairs):
                return rank
        return None

    @staticmethod
    def _text_width(text, label_w):
        """Bề rộng chữ bắt đầu ở mép trái của `text`, tới khoảng trống đầu tiên rộng hơn một dấu cách."""
        columns = text.max(axis=0).astype(np.float32) - np.median(text)
        peak = np.percentile(columns[:label_w], 95)
        if peak < RANK_CONTRAST_MIN:
            return 0
        ink = np.flatnonzero(columns > RANK_CONTRAST * peak)
        ends = np.flatnonzero(np.diff(ink) > RANK_NAME_GAP)
        return int(ink[ends[0] if len(ends) else -1] - ink[0] + 1)
