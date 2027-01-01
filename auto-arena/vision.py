"""Read-only Arena screen recognition in shared base-frame coordinates."""

from pathlib import Path
from importlib.util import module_from_spec, spec_from_file_location
import sys

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / 'shared'))

from base_frame import BASE_H, BASE_W, sharp_width
from base_layout import layout, shift_reg, to_base
from bot_base import VisionMixin
from steam_window import connection_loading
from arena import FRIENDSHIP, FRIENDSHIP_PER_PURCHASE, Observation, SKYSTONE, SKYSTONE_PER_PURCHASE


# Calibration state, template crop, horizontal anchor (left, centre, right).
MARKERS = {
    'date_changed': ('popup_date_changed', (398, 146, 562, 182), 1),
    'connection_lost': ('connection_error_retry', (284, 227, 675, 258), 1),
    'connection_retry': ('connection_error_retry', (430, 313, 530, 365), 1),
    'unassigned_hero': ('popup_unassigned_hero', (390, 130, 565, 152), 1),
    'purchase_flags': ('popup_purchase_flags_skystone', (394, 106, 566, 130), 1),
    'purchase_quick_match': ('popup_purchase_quick_match_skystone', (330, 104, 630, 130), 1),
    'cancel_quick_match': ('popup_purchase_quick_match_skystone', (320, 371, 402, 394), 1),
    'skystone': ('popup_purchase_flags_skystone', (518, 238, 565, 305), 1),
    'flag_price': ('popup_purchase_flags_skystone', (527, 290, 550, 307), 1),
    'friendship': ('popup_purchase_flags_friendship', (302, 238, 349, 305), 1),
    'friendship_price': ('popup_purchase_flags_friendship', (306, 290, 340, 307), 1),
    'buy': ('popup_purchase_flags_skystone', (529, 394, 588, 433), 1),
    'quick_victory': ('quick_battle_victory', (374, 90, 585, 150), 1),
    'quick_confirm': ('quick_battle_victory', (523, 459, 596, 493), 1),
    'victory': ('victory', (350, 159, 609, 210), 1),
    'defeat': ('defeat', (365, 160, 595, 209), 1),
    'battle_confirm': ('defeat', (849, 477, 910, 517), 2),
    'arena_vs': ('battle_auto_off', (441, 5, 515, 54), 1),
    'auto_off': ('battle_auto_off', (829, 14, 861, 42), 2),
    'npc_list': ('npc_list_ready', (230, 75, 370, 102), 0),
    'npc_third': ('npc_list_ready', (232, 326, 256, 350), 1),
    'npc_challenge': ('npc_list_selected', (422, 480, 538, 515), 1),
    'npc_reward': ('npc_team_ready_normal', (590, 405, 691, 442), 2),
    'npc_start': ('npc_team_ready_normal', (597, 480, 676, 513), 2),
    'npc_quick_match': ('npc_team_ready_quick', (586, 480, 684, 513), 2),
    'flag_cost': ('npc_team_ready_normal', (512, 480, 534, 511), 2),
    'hud_skystone': ('npc_team_ready_normal', (645, 15, 659, 36), 2),
    'quick_toggle_off': ('npc_team_ready_normal', (703, 478, 730, 514), 2),
    'quick_toggle_on': ('npc_team_ready_quick', (703, 478, 730, 514), 2),
    'opponents_list': ('opponents_1hero_free', (385, 434, 578, 466), 1),
    'hud_gold': ('opponents_1hero_free', (533, 13, 557, 37), 2),
    'refresh_free': ('opponents_1hero_free', (645, 76, 715, 98), 2),
    'refresh_cooldown': ('opponents_refresh_cooldown', (636, 76, 695, 98), 2),
    'opponents_retry': ('opponents_retry_selected', (422, 480, 538, 515), 1),
    'popup_refresh': ('popup_refresh_free', (430, 145, 530, 180), 1),
    'refresh_cancel': ('popup_refresh_free', (325, 358, 405, 388), 1),
    'refresh_free_pill': ('popup_refresh_free', (474, 360, 560, 388), 1),
    'refresh_confirm': ('popup_refresh_free', (566, 360, 642, 388), 1),
    'refresh_gold_icon': ('popup_refresh_paid', (458, 358, 488, 388), 1),
    'refresh_paid_confirm': ('popup_refresh_paid', (566, 360, 642, 388), 1),
    'remaining_refreshes': ('popup_refresh_paid', (395, 300, 525, 323), 1),
    'refresh_break_streak': ('popup_refresh_paid_break_streak', (300, 206, 660, 244), 1),
    'battle_streak': ('team_ready_normal', (125, 480, 305, 498), 0),
    'battle_quick_off': ('team_ready_normal', (703, 478, 730, 514), 2),
    'rank_up_line': ('rank_up', (458, 308, 502, 326), 1),
    'rank_up_confirm': ('rank_up', (420, 472, 540, 512), 1),
    'promotion_rewards': ('popup_promotion_reward', (370, 120, 590, 156), 1),
    'promotion_close': ('popup_promotion_reward', (435, 376, 525, 424), 1),
    'friendship_title': ('tap_close_friendship', (402, 108, 734, 138), 1),
    'friendship_close': ('tap_close_friendship', (520, 408, 616, 432), 1),
}
# How far above and below its box a marker is searched; the friendship popup is lower when it unlocks nothing.
SEARCH_Y = 20
SEARCH_Y_OF = {'friendship_title': 70, 'friendship_close': 70}

# Currency on the flag purchase popup: left edge of its box, markers, price.
FLAG_OPTIONS = {
    FRIENDSHIP: (284, ('friendship', 'friendship_price'), FRIENDSHIP_PER_PURCHASE),
    SKYSTONE: (500, ('skystone', 'flag_price'), SKYSTONE_PER_PURCHASE),
}
FLAG_OPTION_W = 175
FLAG_OPTION_Y = 231, 327
# The selected box has a bright border on all four sides: >= 209 there, <= 27 around the other box at all 15 sizes.
FLAG_BORDER_ON = 150
FLAG_BORDER_OFF = 80

SLOT_TOP = 128
SLOT_HEIGHT = 80
SLOT_STRIDE = 96
SLOT_TAP_X = 481
# Measured on all 15 sizes: normal red <= 2.8, lost red >= 33.2; unselected gold <= 9.1, selected gold >= 90.0.
RED_ROW_THRESHOLD = 20.0
# Rows flash yellow while a list is replaced, which is red too. Green minus blue: lost row <= 4.8, flash >= 133.
YELLOW_ROW_THRESHOLD = 20.0
SELECTED_GOLD_THRESHOLD = 45.0
# Measured on all 15 sizes: active cooldown p95 in 136..149; exhausted 0/30 p95 in 70..77.
COOLDOWN_BRIGHT_P95 = 110.0

PORTRAIT_D = 54
AVATAR_X = 262.0
PORTRAIT_X0 = 459.5
PORTRAIT_STRIDE = 62.0
PORTRAIT_Y_OFFSET = 42.0
# Measured on the 135 saved lists: empty std <= 16.1 (highest in a selected row), portrait std >= 29.4 (icons >= 30.5).
EMPTY_STD = 20.0
# Close to the empty side: the darkest hero (c1178) can come down to about 23.5 on a list.
OCCUPIED_STD = 22.0
# Measured on the 135 saved lists, lowest portrait of a row: same list >= 0.98, other lists <= 0.54, any two sizes.
SAME_PORTRAIT = 0.75
BOARD_D = 18

PRICE_INK = 120
# Wider than any gap inside a number (4 px).
PRICE_CLEAR = 6
# The price is centred: first + last ink column is 60 or 61 at every saved size, and also for the 5 and 6 digits on
# Secret Shop's buy button. A number cut on either side is off centre; 1 px more here would pass a sliver of a "1".
PRICE_CENTRED = range(59, 63)

TARGETS = {
    'connection_lost': {'connection_retry': 'connection_retry'},
    'purchase_quick_match': {'cancel_quick_match': 'cancel_quick_match'},
    'npc_list': {'select_npc': 'npc_third'},
    'npc_selected': {'select_npc': 'npc_third', 'challenge': 'npc_challenge'},
    'npc_team_ready': {'start': 'npc_start'},
    'npc_team_quick': {'quick_match': 'npc_quick_match', 'quick_toggle': 'quick_toggle_on'},
    'battle_team_ready': {'start': 'npc_start'},
    'battle_team_quick': {'quick_match': 'npc_quick_match', 'quick_toggle': 'quick_toggle_on'},
    'battle_auto_off': {'auto': 'auto_off'},
    'victory': {'confirm_result': 'battle_confirm'},
    'defeat': {'confirm_result': 'battle_confirm'},
    'quick_victory': {'confirm_result': 'quick_confirm'},
    'rank_up': {'confirm_rank_up': 'rank_up_confirm'},
    'promotion_reward': {'close_promotion': 'promotion_close'},
    'friendship_up': {'close_friendship': 'friendship_close'},
}

TEAM_SCREENS = ('npc_team_ready', 'npc_team_quick', 'battle_team_ready', 'battle_team_quick')
OPPONENT_SCREENS = ('opponents', 'opponents_selected', 'opponents_retry')
COVERED_ANCHORS = ('npc_list', 'opponents_list', 'npc_reward', 'battle_streak', 'arena_vs', 'rank_up_line')


def read_image(path):
    return cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)


def portrait_mask(size=PORTRAIT_D):
    """Inner circle excluding top-left class/shield badge, top-right level badge, and bottom stars."""
    yy, xx = np.mgrid[:size, :size]
    center = (size - 1) / 2.0
    r2 = (xx - center) ** 2 + (yy - center) ** 2
    mask = (
        (r2 <= (size * 0.42) ** 2)
        & ~((xx < size * 0.34) & (yy < size * 0.42))
        & ~((xx > size * 0.66) & (yy < size * 0.42))
        & (yy < size * 0.76)
    )
    return mask


PORTRAIT_MASK = portrait_mask()
BOARD_MASK = portrait_mask(BOARD_D)


class BoardPicture:
    """One opponent list as pictures: in each row the player's avatar and the 4 defense portraits."""

    def __init__(self, portraits):
        self.portraits = portraits  # (3 rows, 5 places, pixels), unit length, all 0 for an empty place

    def differs(self, other):
        """True for another list. Two rows must differ, so that a message over one row is not a new list."""
        alike = (self.portraits * other.portraits).sum(axis=2)
        empty, other_empty = ~self.portraits.any(axis=2), ~other.portraits.any(axis=2)
        alike[empty & other_empty] = 1.0
        # An avatar too dark to compare on one side says nothing; the defense decides.
        alike[:, 0][empty[:, 0] | other_empty[:, 0]] = 1.0
        return int((alike.min(axis=1) < SAME_PORTRAIT).sum()) >= 2


def load_number_reader():
    shop = ROOT.parent / 'secret-shop'
    spec = spec_from_file_location('arena_shop_ocr', shop / 'ocr.py')
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.NumberReader(shop / 'assets/digits.npz', shop / 'assets/glyphs.npz')


class ArenaVision(VisionMixin):
    def __init__(self, assets):
        self.t = {name: read_image(assets / f'{name}.png') for name in MARKERS}
        self._tmean = {name: template.mean() for name, template in self.t.items()}
        self.numbers = load_number_reader()

    def observations(self, raw):
        return self._scan(raw)[2]

    def diagnose(self, raw):
        _, _, marks = self._scan(raw)
        if not marks:
            return 'no frame'
        scored = sorted(((score, bright, name) for name, (score, bright, _) in marks.items()), reverse=True)
        return ' '.join(
            f'{name}={score:.2f}/b{bright:.2f}'
            for i, (score, bright, name) in enumerate(scored)
            if i < 5 or score >= self.SCREEN_THRESHOLD - 0.15
        )

    def _scan(self, raw):
        if raw is None or sharp_width(raw.shape[1], raw.shape[0]) < BASE_W:
            return None, None, {}
        frame = to_base(raw)
        offsets = layout(frame)
        matches = {}
        for name, (_, (x0, y0, x1, y1), anchor) in MARKERS.items():
            dy = SEARCH_Y_OF.get(name, SEARCH_Y)
            region = shift_reg((x0 - 30, max(0, y0 - dy), x1 + 30, min(BASE_H, y1 + dy)),
                               offsets[anchor], frame.shape[1])
            if name in ('hud_gold', 'hud_skystone'):
                region = 420, 8, frame.shape[1] - 105, 44
            matches[name] = self._locate(frame, name, region)
        return frame, offsets, matches

    def is_screen(self, raw):
        return self.inspect(raw).screen

    def inspect(self, raw):
        frame, offsets, marks = self._scan(raw)
        screen = self._screen(marks)
        if frame is not None and screen != 'connection_lost' and connection_loading(frame, frame.shape[1]):
            return Observation('server_spinner', {})
        targets = {}
        for action, name in TARGETS.get(screen, {}).items():
            if self._visible(marks, name):
                x, y, w, h = marks[name][2]
                targets[action] = x + w // 2, y + h // 2
        if screen in ('npc_team_ready', 'battle_team_ready'):
            for name in ('quick_toggle_off', 'battle_quick_off'):
                if self._visible(marks, name):
                    x, y, w, h = marks[name][2]
                    targets['quick_toggle'] = x + w // 2, y + h // 2
                    break
        if screen == 'popup_refresh_free':
            if self._visible(marks, 'refresh_free_pill') and self._visible(marks, 'refresh_confirm'):
                x, y, w, h = marks['refresh_confirm'][2]
                targets['confirm_refresh'] = x + w // 2, y + h // 2
            if self._visible(marks, 'refresh_cancel'):
                x, y, w, h = marks['refresh_cancel'][2]
                targets['cancel_refresh'] = x + w // 2, y + h // 2
            rem = self._remaining_refreshes(frame, marks)
            break_streak = self._visible(marks, 'refresh_break_streak')
            return Observation(screen, targets, remaining_refreshes=rem, break_streak=break_streak)
        if screen == 'popup_refresh_paid':
            if self._visible(marks, 'refresh_cancel'):
                x, y, w, h = marks['refresh_cancel'][2]
                targets['cancel_refresh'] = x + w // 2, y + h // 2
            cost = self._refresh_cost(frame, marks)
            if self._visible(marks, 'refresh_gold_icon') and self._visible(marks, 'refresh_paid_confirm') and cost:
                x, y, w, h = marks['refresh_paid_confirm'][2]
                targets['confirm_refresh_paid'] = x + w // 2, y + h // 2
            rem = self._remaining_refreshes(frame, marks)
            break_streak = self._visible(marks, 'refresh_break_streak')
            return Observation(screen, targets, refresh_cost=cost, remaining_refreshes=rem, break_streak=break_streak)
        if screen in OPPONENT_SCREENS:
            _, dx_c, dx_r = offsets
            for i in range(3):
                targets[f'slot_{i}'] = SLOT_TAP_X + dx_c, SLOT_TOP + SLOT_HEIGHT // 2 + SLOT_STRIDE * i
            if screen == 'opponents_selected' and self._visible(marks, 'npc_challenge'):
                x, y, w, h = marks['npc_challenge'][2]
                targets['challenge'] = x + w // 2, y + h // 2
            cooldown_minutes = None
            refresh_exhausted = False
            if self._visible(marks, 'refresh_free'):
                x, y, w, h = marks['refresh_free'][2]
                targets['refresh_free'] = x + w // 2, y + h // 2
            else:
                cd_box = frame[72:102, 585 + dx_r:735 + dx_r]
                if cd_box.size and float(np.percentile(cd_box, 95)) < COOLDOWN_BRIGHT_P95:
                    refresh_exhausted = True
                elif self._visible(marks, 'refresh_cooldown'):
                    x, y, w, h = marks['refresh_cooldown'][2]
                    targets['refresh_paid'] = x + w // 2, y + h // 2
                    cooldown_minutes = self._cooldown_minutes(frame, marks)
            lost, selected = self._opponent_slots(frame, dx_c)
            gold = self._gold_balance(frame, marks)
            return Observation(screen, targets, lost_slots=lost, selected_slot=selected,
                               gold=gold, cooldown_minutes=cooldown_minutes,
                               refresh_exhausted=refresh_exhausted, board=self._board_picture(frame, dx_c))
        if screen in ('npc_list', 'npc_selected'):
            _, dx_c, _ = offsets
            _, selected = self._opponent_slots(frame, dx_c)
            return Observation(screen, targets, selected_slot=selected)
        price = currency = None
        if screen == 'purchase_flags':
            option = self._selected_flag_option(frame, offsets[1])
            if option and all(self._visible(marks, name) for name in (*FLAG_OPTIONS[option][1], 'buy')):
                x, y, w, h = marks['buy'][2]
                targets['buy_flags'] = x + w // 2, y + h // 2
                currency, price = option, FLAG_OPTIONS[option][2]
        if screen not in ('purchase_flags', *TEAM_SCREENS):
            return Observation(screen, targets)
        return Observation(screen, targets, self._flag_balance(frame, marks), self._skystone_balance(frame, marks), price,
                           currency)

    def _selected_flag_option(self, frame, dx_c):
        """The currency Buy would spend, None unless exactly one option has its border and the other has none."""
        light = frame[:, :, 1:].min(axis=2)
        top, bottom = FLAG_OPTION_Y
        selected = []
        for currency, (left, _, _) in FLAG_OPTIONS.items():
            left += dx_c
            right = left + FLAG_OPTION_W
            edges = [light[y - 4:y + 5, left + 10:right - 10].max(axis=0) for y in (top, bottom)]
            edges += [light[top + 10:bottom - 10, x - 4:x + 5].max(axis=1) for x in (left, right)]
            levels = [float(np.percentile(edge, 10)) for edge in edges]
            if min(levels) >= FLAG_BORDER_ON:
                selected.append(currency)
            elif max(levels) > FLAG_BORDER_OFF:
                return None
        return selected[0] if len(selected) == 1 else None

    def _opponent_slots(self, frame, dx_c):
        lost = set()
        selected = []
        for i in range(3):
            y0 = SLOT_TOP + SLOT_STRIDE * i
            y1 = y0 + SLOT_HEIGHT
            mid = frame[y0 + 4:y0 + 18, 300 + dx_c:420 + dx_c].mean(axis=(0, 1))
            right = frame[y0 + 6:y1 - 14, 708 + dx_c:734 + dx_c].mean(axis=(0, 1))
            red = min(float(mid[2] - max(mid[0], mid[1])), float(right[2] - max(right[0], right[1])))
            yellow = max(float(mid[1] - mid[0]), float(right[1] - right[0]))
            if red >= RED_ROW_THRESHOLD and yellow < YELLOW_ROW_THRESHOLD:
                lost.add(i)
            bottom = frame[y1 - 8:y1, 400 + dx_c:680 + dx_c].mean(axis=(0, 1))
            gold = float(min(bottom[2], bottom[1]) - bottom[0])
            if gold >= SELECTED_GOLD_THRESHOLD:
                selected.append(i)
        return frozenset(lost), (selected[0] if len(selected) == 1 else None)

    def _board_picture(self, frame, dx_c):
        """Returns a BoardPicture, or None while a row lacks every defense portrait. A dark avatar is an empty place."""
        portraits = np.zeros((3, 5, 3 * int(BOARD_MASK.sum())), np.float32)
        columns = AVATAR_X, *(PORTRAIT_X0 + PORTRAIT_STRIDE * k for k in range(4))
        for slot in range(3):
            y = SLOT_TOP + PORTRAIT_Y_OFFSET + SLOT_STRIDE * slot
            for place, x in enumerate(columns):
                patch = cv2.getRectSubPix(frame, (PORTRAIT_D, PORTRAIT_D), (x + dx_c, y))
                std = float(patch[PORTRAIT_MASK].std())
                if std <= EMPTY_STD or place == 0 and std < OCCUPIED_STD:
                    continue
                if std < OCCUPIED_STD:
                    return None
                small = cv2.resize(patch, (BOARD_D, BOARD_D), interpolation=cv2.INTER_AREA)
                small = small[BOARD_MASK].astype(np.float32)
                small -= small.mean()
                portraits[slot, place] = small.ravel() / np.linalg.norm(small)
        return BoardPicture(portraits) if portraits[:, 1:].any(axis=(1, 2)).all() else None

    def _flag_balance(self, frame, marks):
        if not self._visible(marks, 'flag_cost'):
            return None
        x = marks['flag_cost'][2][0]
        red = frame[482:509, x + 24:x + 76, 2]
        active = red.max(axis=0) > 110
        runs = []
        start = None
        for i, on in enumerate(active):
            if on and start is None:
                start = i
            elif not on and start is not None:
                runs.append((start, i))
                start = None
        if start is not None:
            runs.append((start, len(active)))
        if len(runs) < 3:
            return None
        x_bal = max(0, runs[2][0] - 2)
        yellow = cv2.cvtColor(red[:, x_bal:], cv2.COLOR_GRAY2BGR)
        return self.numbers.read(yellow, (0, 3, yellow.shape[1], 24))

    def _skystone_balance(self, frame, marks):
        score, _, (x, _, _, _) = marks['hud_skystone']
        if score < 0.85:
            return None
        display = frame[12:37, x + 17:x + 79]
        peak = display[3:-3].min(axis=2).max()
        if peak < 30:
            return None
        display = (display.astype(np.float32) * (255 / int(peak))).clip(0, 255).astype(np.uint8)
        return self.numbers.read(display, (0, 3, display.shape[1], 22))

    def _read_int(self, bgr):
        val = self.numbers.read(bgr, (0, 0, bgr.shape[1], bgr.shape[0]))
        if val is not None:
            return val
        val, sure, _ = self.numbers.read_knn_ex(bgr, (0, 0, bgr.shape[1], bgr.shape[0]))
        return val if isinstance(val, int) and sure else None

    def _gold_balance(self, frame, marks):
        if not self._visible(marks, 'hud_gold') or marks['hud_skystone'][0] < 0.85:
            return None
        # Between the two icons: the bar moves and the space grows with the number.
        display = frame[12:37, marks['hud_gold'][2][0] + 21:marks['hud_skystone'][2][0] - 2]
        if display.size == 0:
            return None
        peak = int(display[3:-3].min(axis=2).max())
        if peak < 30:
            return None
        display = (display.astype(np.float32) * (255 / peak)).clip(0, 255).astype(np.uint8)
        return self.numbers.read(display, (0, 3, display.shape[1], 22))

    def _refresh_cost(self, frame, marks):
        if not self._visible(marks, 'refresh_gold_icon') or not self._visible(marks, 'refresh_paid_confirm'):
            return None
        x, y, _, _ = marks['refresh_gold_icon'][2]
        crop = frame[y + 2:y + 27, x + 30:marks['refresh_paid_confirm'][2][0], 2]
        if crop.size == 0:
            return None
        peak = int(crop.max())
        if peak < 120:
            return None
        norm = (crop.astype(np.float32) * (255 / peak)).clip(0, 255).astype(np.uint8)
        ink = np.flatnonzero((norm[1:-1] > PRICE_INK).any(axis=0))
        # A cut number would read as a smaller one.
        if (not len(ink) or ink[0] < 1 or ink[-1] >= norm.shape[1] - PRICE_CLEAR
                or ink[0] + ink[-1] not in PRICE_CENTRED):
            return None
        bgr = cv2.cvtColor(norm[:, max(0, ink[0] - 4):], cv2.COLOR_GRAY2BGR)
        return self.numbers.read(bgr, (0, 1, bgr.shape[1], bgr.shape[0] - 1))

    def _remaining_refreshes(self, frame, marks):
        if not self._visible(marks, 'remaining_refreshes'):
            return None
        x, y, w, _ = marks['remaining_refreshes'][2]
        sub = frame[y + 1:y + 23, x + w:x + w + 70].min(axis=2)
        if sub.size == 0:
            return None
        peak = int(sub.max())
        if peak < 120:
            return None
        norm = (sub.astype(np.float32) * (255 / peak)).clip(0, 255).astype(np.uint8)
        mask = (norm > 160).astype(np.uint8)
        n, _, st, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
        comps = sorted((int(st[i][0]), int(st[i][1]), int(st[i][2]), int(st[i][3]))
                       for i in range(1, n) if st[i][3] >= 8)
        if len(comps) < 3:
            return None
        slash_x = comps[-3][0]
        left_comps = comps[:-3]
        if not left_comps:
            return None
        start_x = left_comps[0][0]
        for i in range(len(left_comps) - 1, 0, -1):
            prev_end = left_comps[i - 1][0] + left_comps[i - 1][2]
            if left_comps[i][0] - prev_end > 4:
                start_x = left_comps[i][0]
                break
        digits = norm[:, max(0, start_x - 1):max(start_x, slash_x)]
        if digits.size == 0:
            return None
        padded = np.pad(digits, ((2, 2), (4, 4)), mode='constant', constant_values=0)
        return self._read_int(cv2.cvtColor(padded, cv2.COLOR_GRAY2BGR))

    def _cooldown_minutes(self, frame, marks):
        if not self._visible(marks, 'refresh_cooldown'):
            return None
        x = marks['refresh_cooldown'][2][0]
        sub = frame[76:98, x + 55:x + 92].min(axis=2)
        if sub.size == 0:
            return None
        peak = int(sub.max())
        if peak < 100:
            return None
        norm = (sub.astype(np.float32) * (255 / peak)).clip(0, 255).astype(np.uint8)
        mask = (norm > 140).astype(np.uint8)
        n, _, st, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
        comps = sorted((int(st[i][0]), int(st[i][1]), int(st[i][2]), int(st[i][3]))
                       for i in range(1, n) if st[i][3] >= 6)
        if len(comps) < 2:
            return None
        digits = norm[:, max(0, comps[0][0] - 1):max(comps[0][0], comps[-1][0])]
        if digits.size == 0:
            return None
        padded = np.pad(digits, ((2, 2), (4, 4)), mode='constant', constant_values=0)
        return self._read_int(cv2.cvtColor(padded, cv2.COLOR_GRAY2BGR))

    def _visible(self, marks, name):
        score, brightness, _ = marks[name]
        return score >= self.SCREEN_THRESHOLD and brightness > self.COVERED_BRIGHT

    def _screen(self, marks):
        def visible(name):
            return self._visible(marks, name)

        if not marks:
            return 'unknown'
        for name in ('date_changed', 'connection_lost', 'unassigned_hero'):
            if visible(name):
                return name
        if visible('popup_refresh'):
            return 'popup_refresh_free' if visible('refresh_free_pill') else 'popup_refresh_paid'
        if visible('friendship_title') and visible('friendship_close'):
            return 'friendship_up'
        for name in ('purchase_flags', 'purchase_quick_match', 'quick_victory', 'victory', 'defeat'):
            if visible(name):
                return name
        if visible('promotion_rewards'):
            return 'promotion_reward'
        if visible('rank_up_line') and visible('rank_up_confirm'):
            return 'rank_up'
        if visible('arena_vs') and visible('auto_off'):
            return 'battle_auto_off'
        if visible('npc_reward'):
            if visible('npc_quick_match'):
                return 'npc_team_quick'
            if visible('npc_start'):
                return 'npc_team_ready'
        if visible('battle_streak'):
            if visible('npc_quick_match'):
                return 'battle_team_quick'
            if visible('npc_start'):
                return 'battle_team_ready'
        if visible('npc_list'):
            return 'npc_selected' if visible('npc_challenge') else 'npc_list'
        if visible('opponents_list'):
            if visible('opponents_retry'):
                return 'opponents_retry'
            return 'opponents_selected' if visible('npc_challenge') else 'opponents'
        for name in COVERED_ANCHORS:
            score, brightness, _ = marks[name]
            if score >= self.SCREEN_THRESHOLD and brightness <= self.COVERED_BRIGHT:
                return 'covered'
        return 'unknown'
