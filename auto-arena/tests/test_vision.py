"""Verify Arena recognition against the local calibration sets."""

import _common

from dataclasses import replace
from pathlib import Path
import unittest

import numpy as np

from arena import ArenaRun, FRIENDSHIP, Options, SKYSTONE
from build_assets import build
from vision import (ArenaVision, AVATAR_X, EMPTY_STD, OCCUPIED_STD, PORTRAIT_D, PORTRAIT_MASK, PORTRAIT_Y_OFFSET, ROOT,
                    SLOT_HEIGHT, SLOT_STRIDE, SLOT_TOP, layout, read_image, to_base)


VERSION = 'epic_seven_1.0.1057'
CALIB = ROOT / 'calib' / VERSION
COMMON = ROOT.parent / 'calib' / 'game_common' / VERSION
SHOP = ROOT.parent / 'secret-shop' / 'calib' / VERSION
SCREEN_BY_CAPTURE = {
    'battle_auto_off': 'battle_auto_off',
    'defeat': 'defeat',
    'npc_list_ready': 'npc_list',
    'npc_list_selected': 'npc_selected',
    'npc_team_ready_normal': 'npc_team_ready',
    'npc_team_ready_quick': 'npc_team_quick',
    'list_change_paid_flash': 'opponents',
    'list_change_paid_new': 'opponents',
    'list_change_paid_old': 'opponents',
    'list_change_paid_sparkle': 'opponents',
    'list_change_win_flash': 'opponents',
    'list_change_win_new': 'opponents',
    'list_change_win_old': 'opponents',
    'list_change_win_sparkle': 'opponents',
    'list_slot_selecting': 'opponents_selected',
    'opponents_1hero_free': 'opponents',
    'opponents_1hero_selected_free': 'opponents_selected',
    'opponents_2hero_cooldown': 'opponents',
    'opponents_3hero_cooldown': 'opponents',
    'opponents_after_loss': 'opponents',
    'opponents_refresh_cooldown': 'opponents',
    'opponents_refresh_limit': 'opponents',
    'opponents_retry_selected': 'opponents_retry',
    'opponents_streak_selected_free': 'opponents_selected',
    'popup_promotion_reward': 'promotion_reward',
    'popup_purchase_flags_friendship': 'purchase_flags',
    'popup_purchase_flags_skystone': 'purchase_flags',
    'popup_purchase_quick_match_skystone': 'purchase_quick_match',
    'popup_refresh_free': 'popup_refresh_free',
    'popup_refresh_paid': 'popup_refresh_paid',
    'popup_refresh_paid_5digit': 'popup_refresh_paid',
    'popup_refresh_paid_break_streak': 'popup_refresh_paid',
    'popup_unassigned_hero': 'unassigned_hero',
    'quick_battle_victory': 'quick_victory',
    'rank_up': 'rank_up',
    'team_ready_normal': 'battle_team_ready',
    'team_ready_quick': 'battle_team_quick',
    'victory': 'victory',
}


@unittest.skipUnless(CALIB.is_dir() and COMMON.is_dir(), 'local calibration captures unavailable')
class ArenaVisionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assets = Path(_common.temp.name) / 'assets'
        build(CALIB, COMMON, assets)
        cls.vision = ArenaVision(assets)

    def test_arena_screens_at_every_saved_size(self):
        for path in sorted(CALIB.glob('*.png')):
            capture = path.stem.rsplit('_', 1)[0]
            with self.subTest(capture=path.name):
                self.assertEqual(self.vision.is_screen(read_image(path)),
                                 SCREEN_BY_CAPTURE.get(capture, 'unknown'))

    def test_friendship_popup_at_every_saved_size_and_height(self):
        folder = ROOT.parent / 'auto-repeat-battle' / 'calib' / VERSION
        paths = sorted(folder.glob('tap_close_friendship_*.png'))
        self.assertEqual(len(paths), 15)
        for path in paths:
            frame = to_base(read_image(path))
            lower = frame.copy()  # a popup that unlocks nothing: its title is 38 px lower, its last line 44 px higher
            lower[90:240] = frame[52:202]
            lower[320:400] = frame[364:444]
            lower[400:444] = frame[356:400]
            for picture, y in ((frame, 420), (lower, 376)):
                with self.subTest(capture=path.name, y=y):
                    seen = self.vision.inspect(picture)
                    self.assertEqual((seen.screen, set(seen.targets)), ('friendship_up', {'close_friendship'}))
                    self.assertEqual(seen.targets['close_friendship'][1], y)
        for path in sorted(folder.glob('tap_close_[1-9]*.png')):
            with self.subTest(other=path.name):
                self.assertNotEqual(self.vision.is_screen(read_image(path)), 'friendship_up')

    def test_verified_actions_at_every_saved_size(self):
        slots = {'slot_0', 'slot_1', 'slot_2'}
        captures = {
            'npc_list_ready': {'select_npc'},
            'npc_list_selected': {'select_npc', 'challenge'},
            'npc_team_ready_normal': {'start', 'quick_toggle'},
            'npc_team_ready_quick': {'quick_match', 'quick_toggle'},
            'opponents_1hero_free': {*slots, 'refresh_free'},
            'opponents_1hero_selected_free': {*slots, 'challenge', 'refresh_free'},
            'opponents_2hero_cooldown': {*slots, 'refresh_paid'},
            'opponents_3hero_cooldown': {*slots, 'refresh_paid'},
            'opponents_after_loss': {*slots, 'refresh_free'},
            'opponents_refresh_cooldown': {*slots, 'refresh_paid'},
            'opponents_refresh_limit': set(slots),
            'opponents_retry_selected': {*slots, 'refresh_free'},
            'opponents_streak_selected_free': {*slots, 'challenge', 'refresh_free'},
            'popup_refresh_free': {'confirm_refresh', 'cancel_refresh'},
            'popup_refresh_paid': {'confirm_refresh_paid', 'cancel_refresh'},
            'popup_refresh_paid_break_streak': {'confirm_refresh_paid', 'cancel_refresh'},
            'team_ready_normal': {'start', 'quick_toggle'},
            'team_ready_quick': {'quick_match', 'quick_toggle'},
            'battle_auto_off': {'auto'},
            'victory': {'confirm_result'},
            'quick_battle_victory': {'confirm_result'},
            'defeat': {'confirm_result'},
            'rank_up': {'confirm_rank_up'},
            'popup_promotion_reward': {'close_promotion'},
            'popup_purchase_flags_friendship': {'buy_flags'},
            'popup_purchase_flags_skystone': {'buy_flags'},
            'popup_purchase_quick_match_skystone': {'cancel_quick_match'},
        }
        for capture, actions in captures.items():
            paths = sorted(CALIB.glob(f'{capture}_*.png'))
            self.assertTrue(paths, capture)
            for path in paths:
                with self.subTest(capture=path.name):
                    found = self.vision.inspect(read_image(path))
                    self.assertEqual(set(found.targets), actions)
                    if capture in ('npc_list_ready', 'npc_list_selected'):
                        self.assertTrue(320 <= found.targets['select_npc'][1] <= 400)

    def test_battle_slots_lost_and_selected_at_every_saved_size(self):
        expected = {
            'npc_list_ready': (frozenset(), None),
            'npc_list_selected': (frozenset(), 2),
            'opponents_1hero_free': (frozenset(), None),
            'opponents_1hero_selected_free': (frozenset(), 2),
            'opponents_2hero_cooldown': (frozenset(), None),
            'opponents_3hero_cooldown': (frozenset(), None),
            'opponents_after_loss': (frozenset({2}), None),
            'opponents_refresh_cooldown': (frozenset(), None),
            'opponents_refresh_limit': (frozenset(), None),
            'opponents_retry_selected': (frozenset({2}), 2),
            'opponents_streak_selected_free': (frozenset(), 2),
        }
        for capture, state in expected.items():
            paths = sorted(CALIB.glob(f'{capture}_*.png'))
            self.assertTrue(paths, capture)
            for path in paths:
                with self.subTest(capture=path.name):
                    found = self.vision.inspect(read_image(path))
                    self.assertEqual((found.lost_slots, found.selected_slot), state)

    def test_refresh_popups_and_cooldown_fields_at_every_saved_size(self):
        normal_paid = [p for p in sorted(CALIB.glob('popup_refresh_paid_*.png')) if 'break_streak' not in p.name and '5digit' not in p.name]
        self.assertTrue(normal_paid)
        for path in normal_paid:
            with self.subTest(capture=path.name):
                found = self.vision.inspect(read_image(path))
                self.assertEqual(found.refresh_cost, 5000)
                self.assertEqual(found.remaining_refreshes, 30)
                self.assertFalse(found.break_streak)
        found = self.vision.inspect(read_image(CALIB / 'popup_refresh_paid_5digit_1920x1080.png'))
        self.assertEqual((found.refresh_cost, found.remaining_refreshes, found.break_streak), (10000, 29, False))
        self.assertIn('confirm_refresh_paid', found.targets)
        break_paid = sorted(CALIB.glob('popup_refresh_paid_break_streak_*.png'))
        self.assertTrue(break_paid)
        for path in break_paid:
            with self.subTest(capture=path.name):
                found = self.vision.inspect(read_image(path))
                self.assertEqual(found.refresh_cost, 5000)
                self.assertEqual(found.remaining_refreshes, 1)
                self.assertTrue(found.break_streak)
        for capture in ('opponents_2hero_cooldown', 'opponents_3hero_cooldown', 'opponents_refresh_cooldown'):
            paths = sorted(CALIB.glob(f'{capture}_*.png'))
            self.assertTrue(paths, capture)
            for path in paths:
                with self.subTest(capture=path.name):
                    found = self.vision.inspect(read_image(path))
                    self.assertFalse(found.refresh_exhausted)
                    self.assertIsInstance(found.cooldown_minutes, int)
                    self.assertGreaterEqual(found.cooldown_minutes, 1)
        limit_paths = sorted(CALIB.glob('opponents_refresh_limit_*.png'))
        self.assertTrue(limit_paths)
        for path in limit_paths:
            with self.subTest(capture=path.name):
                found = self.vision.inspect(read_image(path))
                self.assertTrue(found.refresh_exhausted)
                self.assertNotIn('refresh_paid', found.targets)

    def test_gold_on_every_saved_list(self):
        for capture, expected_gold in (('opponents_1hero_free', 44942824), ('opponents_1hero_selected_free', 44942824),
                                       ('opponents_2hero_cooldown', 57344266), ('opponents_3hero_cooldown', 57409266),
                                       ('opponents_after_loss', 249769578), ('opponents_retry_selected', 249769578),
                                       ('opponents_refresh_cooldown', 44271634), ('opponents_refresh_limit', 55899266),
                                       ('opponents_streak_selected_free', 44539794)):
            paths = sorted(CALIB.glob(f'{capture}_*.png'))
            self.assertEqual(len(paths), 15, capture)
            for path in paths:
                with self.subTest(capture=path.name):
                    self.assertEqual(self.vision.inspect(read_image(path)).gold, expected_gold)

    def test_a_cut_refresh_price_is_never_read(self):
        # Without its last digits "5,000" ends in a clean "5"; without its first ones a longer price reads smaller too.
        for path in sorted(CALIB.glob('popup_refresh_paid*.png')):
            with self.subTest(capture=path.name):
                frame, _, marks = self.vision._scan(read_image(path))
                x, y, w, h = marks['refresh_gold_icon'][2]
                price = 10000 if '5digit' in path.name else 5000
                for end in range(x + 35, x + 80):
                    self.assertIsNone(self.vision._refresh_cost(frame[:, :end], marks), end - x)
                for cut in range(1, 60):
                    moved = {**marks, 'refresh_gold_icon': (*marks['refresh_gold_icon'][:2], (x + cut, y, w, h))}
                    self.assertIn(self.vision._refresh_cost(frame, moved), (None, price) if cut < 12 else (None,), cut)

    @staticmethod
    def _priced_popups(size):
        """Yields (price, base picture): the paid popup with a longer price in its pill, centred like its own 5,000.

        18,000, 184,000 and 280,000 are the real pills of Secret Shop's buy popups (same button and font, 4 px further
        left there); the others are put together from the popup's own 5, comma and 0 and the shop's 1."""
        popup = to_base(read_image(CALIB / f'popup_refresh_paid_{size}.png'))
        left = 488 + layout(popup)[1]
        pill = popup[360:385, left:left + 62].copy()
        glyphs = {'5': (pill[:, 11:20], 9), ',': (pill[:, 20:24], 4), '0': (pill[:, 24:33], 8.6)}
        for name, price in (('friendship', 18000), ('covenant', 184000), ('mystic', 280000)):
            shop = to_base(read_image(SHOP / f'popup_buy_{name}_{size}.png'))
            x = 484 + layout(shop)[1]
            if name == 'friendship':
                glyphs['1'] = shop[370:395, x + 7:x + 13].copy(), 8.3
            picture = popup.copy()
            picture[360:385, left + 2:left + 62] = shop[370:395, x + 2:x + 62]
            yield price, picture
        for price in (10000, 50000, 100000, 500000):
            text = f'{price:,}'
            picture = popup.copy()
            area = picture[360:385, left:left + 62]
            area[:, 1:] = pill[:, 9:10]
            x = 30.5 - (sum(glyphs[c][1] for c in text) - 1) / 2
            for c in text:
                part = area[:, round(x):round(x) + glyphs[c][0].shape[1]]
                np.maximum(part, glyphs[c][0][:, :part.shape[1]], out=part)
                x += glyphs[c][1]
            yield price, picture

    @unittest.skipUnless(SHOP.is_dir(), 'local Secret Shop captures unavailable')
    def test_long_refresh_prices_are_read_and_never_as_a_smaller_number(self):
        for size in ('960x540', '1280x720', '1600x900', '1920x1080', '2400x1080'):
            for price, picture in self._priced_popups(size):
                with self.subTest(size=size, price=price):
                    found = self.vision.inspect(picture)
                    self.assertEqual((found.refresh_cost, found.remaining_refreshes), (price, 30))
                    self.assertIn('confirm_refresh_paid', found.targets)
                    _, _, marks = self.vision._scan(picture)
                    x, y, w, h = marks['refresh_gold_icon'][2]
                    end = marks['refresh_paid_confirm'][2][0]
                    read = set()
                    for cut in range(1, 60):
                        for side in (slice(x + 30, x + 30 + cut), slice(x + 92 - cut, x + 92)):
                            hidden = picture.copy()
                            hidden[y:y + 28, side] = picture[y:y + 28, x + 93:x + 94]
                            read.add(self.vision._refresh_cost(hidden, marks))
                        moved = {**marks, 'refresh_gold_icon': (*marks['refresh_gold_icon'][:2], (x + cut, y, w, h))}
                        read.add(self.vision._refresh_cost(picture, moved))
                        read.add(self.vision._refresh_cost(picture[:, :end - cut], marks))
                    self.assertLessEqual(read, {None, price})

    def list_change(self, kind, *names):
        return [self.vision.inspect(read_image(CALIB / f'list_change_{kind}_{name}_1920x1080.png')) for name in names]

    def test_a_list_being_replaced_shows_no_lost_row(self):
        for kind in ('win', 'paid'):
            for name in ('old', 'flash', 'sparkle', 'new'):
                with self.subTest(kind=kind, name=name):
                    self.assertEqual(self.list_change(kind, name)[0].lost_slots, frozenset())

    def test_the_light_of_a_slot_tap_hides_neither_the_row_nor_the_board(self):
        found = self.vision.inspect(read_image(CALIB / 'list_slot_selecting_1920x1080.png'))
        self.assertEqual((found.selected_slot, found.lost_slots), (0, frozenset()))
        self.assertFalse(found.board.differs(self.list_change('win', 'new')[0].board))

    def test_a_real_list_change_is_proven_once_it_stands_still(self):
        # The list before the win is the one that the second paid Refresh brought.
        before = self.list_change('paid', 'new')[0].board
        paid_old = self.list_change('paid', 'old')[0].board
        for kind, board in (('win', before), ('paid', paid_old)):
            frames = self.list_change(kind, 'old', 'old', 'flash', 'sparkle', 'new', 'new')
            for start in range(5):
                with self.subTest(kind=kind, start=start):
                    run = ArenaRun(Options(None, None, None, mode='battle', buy_refresh_gold=True, max_refresh_gold=None), 0)
                    run.board_before, run.lists_due = board, 1
                    due, taps = [], []
                    for i, frame in enumerate(frames[start:]):
                        free = {k: v for k, v in frame.targets.items() if k != 'refresh_paid'}
                        free['refresh_free'] = frame.targets['refresh_paid']
                        action = run.advance(replace(frame, targets=free, cooldown_minutes=None), 10 + i * 0.7)
                        taps.append(action and action.name)
                        due.append(run.lists_due)
                    self.assertEqual(due, [1] * (len(due) - 1) + [0])
                    self.assertNotIn('refresh_free', taps)
                    self.assertEqual(run.lost_slots, set())

    def test_board_picture_tells_boards_apart_at_every_saved_size(self):
        same = {'opponents_1hero_selected_free': 'opponents_1hero_free',
                'opponents_retry_selected': 'opponents_after_loss'}
        boards = {}
        for path in sorted(CALIB.glob('opponents_*.png')):
            capture, size = path.stem.rsplit('_', 1)
            boards[capture, size] = self.vision.inspect(read_image(path)).board
            self.assertIsNotNone(boards[capture, size], path.name)
        self.assertEqual(len(boards), 135)
        for (a, size), board in boards.items():
            for (b, other_size), other in boards.items():
                if size == other_size or '960x540' in (size, other_size):
                    self.assertEqual(board.differs(other), same.get(a, a) != same.get(b, b), (a, size, b, other_size))

    def test_a_board_with_a_row_not_drawn_yet_has_no_picture(self):
        frame = read_image(CALIB / 'opponents_1hero_free_1280x720.png')
        for slot in range(3):
            with self.subTest(slot=slot):
                image = frame.copy()
                y0 = SLOT_TOP + SLOT_STRIDE * slot
                image[round(y0 * 4 / 3):round((y0 + SLOT_HEIGHT) * 4 / 3), round(420 * 4 / 3):round(700 * 4 / 3)] = 40
                self.assertIsNone(self.vision.inspect(image).board)

    def test_a_dark_avatar_neither_hides_a_board_nor_makes_another_one(self):
        def fade(picture, std):
            """The three avatars at this contrast. The middle row keeps its own when std is a tuple's second item."""
            out = picture.copy()
            for slot in range(3):
                x = round(AVATAR_X) + layout(picture)[1] - PORTRAIT_D // 2 - 1
                y = SLOT_TOP + round(PORTRAIT_Y_OFFSET) + SLOT_STRIDE * slot - PORTRAIT_D // 2 - 1
                part = picture[y:y + PORTRAIT_D + 2, x:x + PORTRAIT_D + 2].astype(np.float32)
                own = float(part[1:-1, 1:-1][PORTRAIT_MASK].std())
                out[y:y + PORTRAIT_D + 2, x:x + PORTRAIT_D + 2] = ((part - part.mean()) * std / own + part.mean()).clip(0, 255)
            return out

        captures = ('opponents_1hero_free', 'opponents_1hero_selected_free', 'opponents_2hero_cooldown', 'opponents_3hero_cooldown',
                    'opponents_after_loss', 'opponents_refresh_cooldown', 'opponents_refresh_limit', 'opponents_streak_selected_free')
        frames = {name: to_base(read_image(CALIB / f'{name}_1280x720.png')) for name in captures}
        own = {name: self.vision.inspect(frame).board for name, frame in frames.items()}
        for std in (5, EMPTY_STD - 1, (EMPTY_STD + OCCUPIED_STD) / 2, OCCUPIED_STD + 1):
            for name, frame in frames.items():
                board = self.vision.inspect(fade(frame, std)).board
                self.assertIsNotNone(board, (name, std))
                for other, picture in own.items():
                    with self.subTest(std=std, faded=name, other=other):
                        same = name == other or {name, other} == set(captures[:2])
                        self.assertEqual((board.differs(picture), picture.differs(board)), (not same,) * 2)

    def test_shared_interruptions(self):
        for capture, screen in (('popup_date_changed', 'date_changed'),
                                ('connection_error_retry', 'connection_lost'),
                                ('connection_loading', 'server_spinner')):
            paths = sorted(COMMON.glob(f'{capture}_*.png'))
            self.assertTrue(paths, capture)
            for path in paths:
                with self.subTest(capture=path.name):
                    found = self.vision.inspect(read_image(path))
                    self.assertEqual(found.screen, screen)
                    if screen == 'connection_lost':
                        self.assertIn('connection_retry', found.targets)

    def test_purchase_currency_and_buy_markers(self):
        for path in sorted(CALIB.glob('popup_purchase_flags_skystone_*.png')):
            with self.subTest(capture=path.name):
                observations = self.vision.observations(read_image(path))
                for name in ('skystone', 'buy'):
                    score, brightness, _ = observations[name]
                    self.assertGreaterEqual(score, self.vision.SCREEN_THRESHOLD)
                    self.assertGreater(brightness, self.vision.COVERED_BRIGHT)

    def test_flag_purchase_numbers(self):
        values = {
            'npc_team_ready_normal': (1, 21133, None, None),
            'npc_team_ready_quick': (1, 6095, None, None),
            'team_ready_normal': (19, 5200, None, None),
            'team_ready_quick': (19, 5200, None, None),
            'popup_purchase_flags_friendship': (None, 4264, 100, FRIENDSHIP),
            'popup_purchase_flags_skystone': (None, 21098, 30, SKYSTONE),
        }
        for state, expected in values.items():
            for path in sorted(CALIB.glob(f'{state}_*.png')):
                with self.subTest(capture=path.name):
                    found = self.vision.inspect(read_image(path))
                    self.assertEqual((found.flags, found.skystone, found.price, found.currency), expected)

    def test_friendship_option_on_every_picture_width(self):
        popup = to_base(read_image(CALIB / 'popup_purchase_flags_friendship_1920x1080.png'))[90:445, 240:720]
        for path in sorted(CALIB.glob('popup_purchase_flags_skystone_*.png')):
            with self.subTest(capture=path.name):
                frame = to_base(read_image(path))
                x = frame.shape[1] // 2 - 240
                frame[90:445, x:x + 480] = popup
                found = self.vision.inspect(frame)
                self.assertEqual((set(found.targets), found.price, found.currency), ({'buy_flags'}, 100, FRIENDSHIP))

    def test_flag_purchase_needs_exactly_one_clear_option(self):
        friendship = to_base(read_image(CALIB / 'popup_purchase_flags_friendship_1920x1080.png'))
        skystone = to_base(read_image(CALIB / 'popup_purchase_flags_skystone_1920x1080.png'))
        left, right = np.s_[222:336, 272:482], np.s_[222:336, 482:690]
        none = friendship.copy()
        none[left] = skystone[left]
        both = friendship.copy()
        both[right] = skystone[right]
        half = friendship.copy()
        half[222:336, 272:365] = skystone[222:336, 272:365]
        covered = friendship.copy()
        covered[238:305, 302:349] = 0
        price = friendship.copy()
        price[290:307, 306:340] = skystone[290:307, 522:556]
        for name, image in dict(none=none, both=both, half=half, covered=covered, price=price).items():
            with self.subTest(name):
                found = self.vision.inspect(image)
                self.assertEqual((found.screen, found.targets, found.price, found.currency), ('purchase_flags', {}, None, None))

    def test_other_tool_frames_are_not_arena(self):
        captures = {
            'secret-shop': ('shop_top_stone5', 'popup_buy_friendship', 'popup_refresh'),
            'idle-forge': ('main', 'challenge_success', 'challenge_popup_ready'),
            'auto-repeat-battle': ('ready_hunt', 'purchase_quick_battling', 'quick_battling_done'),
        }
        for tool, names in captures.items():
            folder = ROOT.parent / tool / 'calib' / VERSION
            for name in names:
                for path in sorted(folder.glob(f'{name}_*.png')):
                    with self.subTest(tool=tool, capture=path.name):
                        self.assertEqual(self.vision.is_screen(read_image(path)), 'unknown')


if __name__ == '__main__':
    unittest.main()
