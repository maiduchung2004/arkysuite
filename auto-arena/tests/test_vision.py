"""Verify Arena recognition against the local calibration sets."""

import _common

from pathlib import Path
import unittest

from build_assets import build
from vision import ArenaVision, ROOT, read_image


VERSION = 'epic_seven_1.0.1057'
CALIB = ROOT / 'calib' / VERSION
COMMON = ROOT.parent / 'calib' / 'game_common' / VERSION
SCREEN_BY_CAPTURE = {
    'battle_auto_off': 'battle_auto_off',
    'defeat': 'defeat',
    'npc_list_ready': 'npc_list',
    'npc_list_selected': 'npc_selected',
    'npc_team_ready_normal': 'npc_team_ready',
    'npc_team_ready_quick': 'npc_team_quick',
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
    'popup_purchase_flags_skystone': 'purchase_flags',
    'popup_purchase_quick_match_skystone': 'purchase_quick_match',
    'popup_refresh_free': 'popup_refresh_free',
    'popup_refresh_paid': 'popup_refresh_paid',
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
        normal_paid = [p for p in sorted(CALIB.glob('popup_refresh_paid_*.png')) if 'break_streak' not in p.name]
        self.assertTrue(normal_paid)
        for path in normal_paid:
            with self.subTest(capture=path.name):
                found = self.vision.inspect(read_image(path))
                self.assertEqual(found.refresh_cost, 5000)
                self.assertEqual(found.remaining_refreshes, 30)
                self.assertFalse(found.break_streak)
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
        for capture, expected_gold in (('opponents_2hero_cooldown', 57344266),
                                       ('opponents_3hero_cooldown', 57409266),
                                       ('opponents_refresh_limit', 55899266)):
            for path in sorted(CALIB.glob(f'{capture}_*.png')):
                with self.subTest(capture=path.name):
                    self.assertEqual(self.vision.inspect(read_image(path)).gold, expected_gold)

    def test_shared_interruptions(self):
        for capture, screen in (('popup_date_changed', 'date_changed'),
                                ('connection_error_retry', 'connection_lost')):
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
            'npc_team_ready_normal': (1, 21133, None),
            'npc_team_ready_quick': (1, 6095, None),
            'team_ready_normal': (19, 5200, None),
            'team_ready_quick': (19, 5200, None),
            'popup_purchase_flags_skystone': (None, 21098, 30),
        }
        for state, expected in values.items():
            for path in sorted(CALIB.glob(f'{state}_*.png')):
                with self.subTest(capture=path.name):
                    found = self.vision.inspect(read_image(path))
                    self.assertEqual((found.flags, found.skystone, found.price), expected)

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
