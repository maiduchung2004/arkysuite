"""Verify read-only Arena defense hero recognition and filtering rules."""

import _common  # noqa: F401

import json
from pathlib import Path
import tempfile
import unittest

import cv2
import numpy as np

from hero_filter import (
    HeroFilter,
    MissingHeroIconError,
    PORTRAIT_D,
    PORTRAIT_STRIDE,
    PORTRAIT_X0,
    PORTRAIT_Y_OFFSET,
    identify_board,
    validate_icons,
)
from arena import Options
from runner import run_arena
from vision import ArenaVision, ROOT, SLOT_STRIDE, SLOT_TOP, read_image

VERSION = 'epic_seven_1.0.1057'
CALIB = ROOT / 'calib' / VERSION
LABELS_PATH = Path(__file__).with_name('calib_heroes.json')
DH_DATA = ROOT.parent / 'draft-helper'


def _has_round_art():
    return (DH_DATA / 'assets' / 'art' / 'round').is_dir() and any((DH_DATA / 'assets' / 'art' / 'round').glob('*.png'))


class HeroFilterLogicTest(unittest.TestCase):
    def _make_icon(self, seed):
        rng = np.random.default_rng(seed)
        img = np.zeros((112, 112, 3), dtype=np.uint8)
        for y in range(0, 112, 16):
            for x in range(0, 112, 16):
                img[y:y + 16, x:x + 16] = rng.integers(0, 255, size=3, dtype=np.uint8)
        alpha = np.full((112, 112, 1), 255, dtype=np.uint8)
        return np.dstack([img, alpha])

    def _make_board(self, rows):
        canvas = np.full((540, 960, 3), 40, dtype=np.uint8)
        for slot, icons in enumerate(rows):
            cy = int(round(SLOT_TOP + PORTRAIT_Y_OFFSET + SLOT_STRIDE * slot))
            for k, bgra in enumerate(icons):
                cx = int(round(PORTRAIT_X0 + PORTRAIT_STRIDE * k))
                small = cv2.resize(bgra[..., :3], (PORTRAIT_D, PORTRAIT_D), interpolation=cv2.INTER_AREA)
                x0 = cx - PORTRAIT_D // 2
                y0 = cy - PORTRAIT_D // 2
                canvas[y0:y0 + PORTRAIT_D, x0:x0 + PORTRAIT_D] = small
        return canvas

    def test_pick_mode_matches_min_count_and_ignores_lost_slots(self):
        a, b, c = self._make_icon(1), self._make_icon(2), self._make_icon(3)
        board = self._make_board([[a], [a, b], [b, c]])
        hf = HeroFilter.from_templates({'h_a': [a], 'h_b': [b]}, mode='pick', min_match=2)
        res = hf.evaluate_board(board, allowed_slots=(0, 1, 2), lost_slots=())
        self.assertEqual(res.eligible_slots, frozenset({1}))
        self.assertEqual(res.rows[1].count, 2)
        self.assertFalse(res.has_unconfirmed)
        res_lost = hf.evaluate_board(board, allowed_slots=(0, 1, 2), lost_slots=(1,))
        self.assertEqual(res_lost.eligible_slots, frozenset())

    def test_avoid_mode_rejects_unconfirmed_row_and_matches_below_min(self):
        a, b = self._make_icon(10), self._make_icon(20)
        # Create a blended icon that lands between MATCH_LOW and MATCH_HIGH.
        blended = cv2.addWeighted(a, 0.52, b, 0.48, 0)
        board = self._make_board([[a], [b], [blended]])
        hf = HeroFilter.from_templates({'h_a': [a]}, mode='avoid', min_match=1)
        res = hf.evaluate_board(board, allowed_slots=(0, 1, 2), lost_slots=())
        # Row 0 has h_a (skip), row 1 is clear h_b (eligible), row 2 may be unconfirmed or non-match.
        self.assertNotIn(0, res.eligible_slots)
        self.assertIn(1, res.eligible_slots)
        if res.rows[2].unconfirmed:
            self.assertNotIn(2, res.eligible_slots)
            self.assertTrue(res.has_unconfirmed)

    def test_avoid_mode_rejects_a_row_without_portraits(self):
        a, b = self._make_icon(10), self._make_icon(20)
        hf = HeroFilter.from_templates({'h_a': [a]}, mode='avoid', min_match=1)
        res = hf.evaluate_board(self._make_board([[], [b], [b, b, b]]))
        self.assertEqual(res.eligible_slots, frozenset({1, 2}))
        self.assertEqual([row.unconfirmed for row in res.rows], [True, False, False])

    def test_skin_variant_counts_as_same_hero(self):
        base, skin = self._make_icon(30), self._make_icon(31)
        board = self._make_board([[skin], [], []])
        hf = HeroFilter.from_templates({'h_hero': [base, skin]}, mode='pick', min_match=1)
        res = hf.evaluate_board(board, allowed_slots=(0, 1, 2), lost_slots=())
        self.assertEqual(res.eligible_slots, frozenset({0}))
        self.assertEqual(res.rows[0].matched, ('h_hero',))

    def test_missing_icon_raises_explicit_error(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(validate_icons(('c1001', 'c9999'), data_dir=td), ('c1001', 'c9999'))
            with self.assertRaises(MissingHeroIconError) as ctx:
                HeroFilter(('c1001',), data_dir=td)
            self.assertEqual(ctx.exception.missing_codes, ('c1001',))


class Pictures:
    """Source, stop and log for run_arena. shown: (capture name or picture, n) in turn; 0 = until the next tap, n = n times."""

    def __init__(self, shown):
        self.shown = [(n, read_image(CALIB / f'{name}_1280x720.png') if isinstance(name, str) else name) for name, n in shown]
        self.now, self.taps = 0.0, []

    def capture(self):
        left, image = self.shown[0]
        if left == 1:
            self.shown.pop(0)
        elif left:
            self.shown[0] = left - 1, image
        return image

    def click(self, *_point, before_down=None):
        if before_down:
            before_down()
        self.shown.pop(0)

    def input_available(self):
        return True

    def wait(self, seconds):
        self.now += seconds

    def is_set(self):
        return self.now > 40 or not self.shown

    def trace(self, text):
        line = text()
        if line.startswith('tap '):
            self.taps.append(line.split()[1])


@unittest.skipUnless(CALIB.is_dir() and _has_round_art(), 'local calib captures or draft-helper round art unavailable')
class HeroFilterCalibTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.labels = json.loads(LABELS_PATH.read_text(encoding='utf-8'))

    def test_identify_all_calib_boards_at_every_saved_size(self):
        for capture, expected_rows in self.labels.items():
            expected = tuple(tuple(r) for r in expected_rows)
            paths = sorted(CALIB.glob(f'{capture}_*.png'))
            self.assertTrue(paths, capture)
            for path in paths:
                with self.subTest(capture=path.name):
                    got = identify_board(read_image(path), data_dir=str(DH_DATA))
                    self.assertEqual(got, expected)

    def test_pick_and_avoid_on_real_calib_boards(self):
        # opponents_3hero_cooldown: row 0 = [c1009, c1104, c1170, c1169], row 1 = [c1166, c1028, c1085, c1062], row 2 = [c1166, c1050, c1062]
        img = read_image(CALIB / 'opponents_3hero_cooldown_1280x720.png')
        hf_pick = HeroFilter(('c1166', 'c1062'), mode='pick', min_match=2, data_dir=str(DH_DATA))
        res_pick = hf_pick.evaluate_board(img)
        self.assertEqual(res_pick.eligible_slots, frozenset({1, 2}))
        self.assertFalse(res_pick.has_unconfirmed)
        hf_avoid = HeroFilter(('c1166',), mode='avoid', min_match=1, data_dir=str(DH_DATA))
        res_avoid = hf_avoid.evaluate_board(img)
        self.assertEqual(res_avoid.eligible_slots, frozenset({0}))
        self.assertFalse(res_avoid.has_unconfirmed)
        self.assertEqual(len(res_avoid.log_lines()), 3)

    def test_rows_with_few_heroes_are_confirmed_at_every_saved_size(self):
        hf = HeroFilter(('c1009',), mode='avoid', min_match=1, data_dir=str(DH_DATA))
        for path in sorted(CALIB.glob('opponents_*.png')):
            if 'opponents_3hero' in path.name:
                continue
            with self.subTest(capture=path.name):
                res = hf.evaluate_board(read_image(path))
                self.assertFalse(res.has_unconfirmed)
                self.assertEqual(res.eligible_slots, frozenset({0, 1, 2}))

    def test_real_pictures_filter_the_board_after_a_win_and_pay_once_for_a_late_board(self):
        vision = ArenaVision(ROOT / 'assets')
        # Every row of the streak board holds the avoided c1166.
        for shown, options, taps, result in (
                ((('opponents_1hero_free', 0), ('opponents_1hero_selected_free', 0), ('team_ready_normal', 0),
                  ('battle_auto_off', 0), ('victory', 0), ('opponents_streak_selected_free', 0),
                  ('popup_refresh_free', 0), ('opponents_streak_selected_free', 3), ('opponents_3hero_cooldown', 0)), {},
                 ['slot_2', 'challenge', 'start', 'auto', 'confirm_result', 'refresh_free', 'confirm_refresh'],
                 (1, 0, 0)),
                ((('opponents_3hero_cooldown', 0), ('popup_refresh_paid', 0), ('opponents_3hero_cooldown', 3),
                  ('opponents_2hero_cooldown', 0), ('popup_refresh_paid_break_streak', 0),
                  ('opponents_2hero_cooldown', 0)),
                 {'buy_refresh_gold': True, 'max_refresh_gold': None},
                 ['refresh_paid', 'confirm_refresh_paid'] * 2, (0, 1, 5000))):
            with self.subTest(taps=taps):
                game = Pictures(shown)
                hero_filter = HeroFilter(('c1166',), mode='avoid', min_match=1, data_dir=str(DH_DATA))
                run = run_arena(vision, game, Options(None, None, mode='battle', allowed_slots=(2,),
                                                      filter_heroes=('c1166',), filter_mode='avoid', **options),
                                game, game, lambda: None, clock=lambda: game.now, hero_filter=hero_filter)
                self.assertEqual(game.taps, taps)
                self.assertEqual((run.free_refreshes, run.gold_refreshes, run.gold_spent), result)

    def test_a_half_drawn_list_is_never_challenged(self):
        # Every row of this list holds the avoided c1062; with portraits 2 to 4 not drawn yet each one looks allowed.
        full = read_image(CALIB / 'opponents_streak_selected_free_1280x720.png')
        half, k = full.copy(), 4 / 3
        for slot in range(3):
            y0, y1 = round((SLOT_TOP + 8 + SLOT_STRIDE * slot) * k), round((SLOT_TOP + 74 + SLOT_STRIDE * slot) * k)
            half[y0:y1, round(488 * k):round(676 * k)] = half[y0:y1, round(690 * k):round(692 * k)].mean(axis=(0, 1))
        hero_filter = HeroFilter(('c1062',), mode='avoid', min_match=1, data_dir=str(DH_DATA))
        self.assertEqual([hero_filter.evaluate_board(image).eligible_slots for image in (half, full)],
                         [frozenset({0, 1, 2}), frozenset()])
        for case, slot, shown, taps in (
                ('selected before the run', 2, [(half, 1), (full, 0)], ['refresh_free']),
                ('selected before the run, two half pictures', 2, [(half, 2), (full, 0)], ['refresh_free']),
                ('drawn after the slot tap', 0, [(half, 0), (full, 0)], ['slot_0', 'refresh_free'])):
            with self.subTest(case=case):
                game = Pictures(shown)
                run_arena(ArenaVision(ROOT / 'assets'), game,
                          Options(None, None, mode='battle', allowed_slots=(slot,), filter_heroes=('c1062',), filter_mode='avoid'),
                          game, game, lambda: None, clock=lambda: game.now, hero_filter=hero_filter)
                self.assertEqual(game.taps, taps)

    def test_negative_frames_return_no_hero(self):
        for capture in ('npc_list_ready', 'victory', 'defeat'):
            path = CALIB / f'{capture}_1280x720.png'
            if not path.is_file():
                continue
            with self.subTest(capture=path.name):
                hf = HeroFilter(('c1001', 'c1062'), mode='pick', min_match=1, data_dir=str(DH_DATA))
                res = hf.evaluate_board(read_image(path))
                for row in res.rows:
                    self.assertEqual(row.matched, ())


if __name__ == '__main__':
    unittest.main()
