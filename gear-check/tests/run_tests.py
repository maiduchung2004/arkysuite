"""Use a temporary settings file only, never the real settings."""
import json
import os
import string
import sys
import tempfile
import threading
import time
import tkinter as tk
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(HERE)), 'tests'))
import _common  # noqa: E402,F401
import app      # noqa: E402
import bulk     # noqa: E402
import gamewin  # noqa: E402
import inventory  # noqa: E402
import i18n     # noqa: E402
import numfmt   # noqa: E402
import report   # noqa: E402
import score    # noqa: E402
import support  # noqa: E402
from fakes import sandbox_report    # noqa: E402

sys.stdout.reconfigure(encoding='utf-8')
RATIOS = {'1:1': 1, '4:3': 4 / 3, '3:2': 3 / 2, '16:10': 16 / 10, '18:9': 2, '20:9': 20 / 9, '21:9': 21 / 9, '32:9': 32 / 9}


def item(level=85, rarity='Epic', enhance=0, main='atk', subs=(), slot=None, gear_set=None, mod=None):
    rows = [{'stat': s, 'value': v} for s, v in subs]
    return {'level': level, 'rarity': rarity, 'enhance': enhance, 'slot': slot, 'set': gear_set, 'main': main,
            'mod': mod, 'subs': rows + [{'stat': None, 'value': None}] * (app.ROWS - len(rows))}


def fresh(stat, value, rarity):
    others = [s for s in ('eff', 'res', 'hp_pct', 'def_pct') if s != stat]
    return [(stat, value)] + [(s, 6) for s in others][:score.START_SUBS[rarity] - 1]


class Score(unittest.TestCase):
    def test_game_score_by_hand(self):
        subs = [('res', 19), ('cc', 9), ('def_pct', 16), ('spd', 6)]
        self.assertEqual(score.game_score('def', subs, 85, 15), 86)
        self.assertEqual(score.fribbels_score(subs), 61)
        self.assertEqual(score.game_score('atk', [('hp_pct', 9), ('atk_pct', 9), ('spd', 15), ('cc', 12)], 88, 15), 92)
        self.assertEqual(score.game_score(None, [], 85, 0), 0)

    def test_game_scores_of_real_items(self):
        with open(os.path.join(HERE, 'fixtures', 'game_scores.json'), encoding='utf-8') as f:
            cards = json.load(f)
        self.assertEqual(len(cards), 209)
        self.assertEqual({c['main'] for c in cards}, set(score.STATS))
        for c in cards:
            subs = [tuple(s) for s in c['subs']]
            self.assertEqual(score.main_shown(c['main'], c['level'], c['enhance']), c['main_shown'], c)
            self.assertEqual(score.game_score(c['main'], subs, c['level'], c['enhance']), c['score'], c)

    def test_main_values(self):
        cases = [('spd', 85, 0, 8), ('spd', 85, 3, 12), ('spd', 85, 6, 17), ('spd', 85, 12, 28), ('spd', 88, 15, 45),
                 ('atk', 88, 0, 103), ('atk', 85, 6, 220), ('def', 88, 4, 111), ('def', 85, 10, 180),
                 ('atk_pct', 85, 9, 34), ('hp_pct', 88, 3, 21), ('cc', 85, 15, 55), ('cd', 88, 15, 70),
                 ('hp', 85, 15, 2700), ('hp', 88, 15, 2765), ('hp', 90, 15, 2835), ('atk', 90, 15, 525), ('eff', 90, 15, 65)]
        for main, level, enhance, shown in cases:
            self.assertEqual(score.main_shown(main, level, enhance), shown, (main, level, enhance))
        self.assertAlmostEqual(score.main_value('spd', 85, 6), 17.6)
        self.assertEqual(score.ENHANCE_STEPS, (0, 3, 6, 9, 12, 15))

    def test_fribbels_score(self):
        self.assertEqual(score.fribbels_score([('spd', 18), ('cc', 12), ('cd', 21), ('atk_pct', 8)]), 87)
        self.assertEqual(score.fribbels_score([]), 0)
        self.assertEqual(score.fribbels_score([('def', 62), ('eff', 10)]), 20)
        self.assertEqual(score.fribbels_score([('atk', 100)]), 9)
        self.assertEqual(score.fribbels_score([('hp', 1000)]), 18)

    def test_flat_stats(self):
        self.assertEqual(score.game_score(None, [('atk', 40)], 85, 0), 3)
        self.assertEqual(score.game_score(None, [('def', 30)], 85, 0), 4)
        self.assertEqual(score.game_score(None, [('hp', 200), ('eff', 10)], 85, 0), 14)
        # Real BlueStacks Lv85 Heroic +0 item (bulk slot 14): def 30 needs weight 0.134 for game score 23.
        self.assertEqual(score.game_score('atk', [('def', 30), ('cc', 5), ('eff', 6)], 85, 0), 23)

    def test_roll_ranges(self):
        self.assertEqual(score.roll_range('spd', 85), (2, 5))
        self.assertEqual(score.roll_range('eff', 88), (5, 9))
        self.assertEqual(score.roll_range('atk', 85, 'Epic'), (33, 46))
        self.assertEqual(score.roll_range('atk', 85, 'Normal'), (29, 42))
        self.assertEqual(score.roll_range('atk_pct', 85, 'Normal'), (4, 7))
        self.assertEqual(score.roll_range('cc', 90), (3, 5))
        values, probs = score.roll_table('spd', 88, 'Epic')
        self.assertEqual(values, (3, 4, 5))
        self.assertAlmostEqual(sum(probs), 1)
        self.assertLess(probs[2], 0.01)

    def test_single_roll_bounds(self):
        cases = [('hp', 85, 'Epic', 157, 202), ('def', 85, 'Heroic', 26, 33), ('atk', 85, 'Rare', 29, 42),
                 ('atk', 88, 'Epic', 37, 53), ('hp', 88, 'Epic', 178, 229), ('hp', 88, 'Heroic', 169, 218),
                 ('def', 88, 'Rare', 28, 36), ('spd', 85, 'Epic', 2, 5), ('spd', 85, 'Heroic', 1, 4),
                 ('spd', 85, 'Rare', 1, 4), ('spd', 88, 'Epic', 3, 5), ('spd', 88, 'Heroic', 2, 4),
                 ('eff', 85, 'Rare', 4, 7), ('cd', 85, 'Rare', 4, 6), ('cd', 88, 'Rare', 4, 7), ('cc', 88, 'Rare', 3, 5),
                 ('atk', 85, 'Good', 29, 42)]
        for stat, level, rarity, lo, hi in cases:
            what = (stat, level, rarity)
            self.assertEqual(score.roll_range(stat, level, rarity), (lo, hi), what)
            for value, odd in ((lo, False), (hi, False), (lo - 1, True), (hi + 1, True)):
                self.assertEqual(score.infer_rolls(fresh(stat, value, rarity), rarity, 0, level)[1], odd, (what, value))
        self.assertEqual(score.roll_range('hp', 85, 'Normal'), (141, 182))
        self.assertFalse(score.infer_rolls([('hp', 314), ('cc', 4), ('cd', 5), ('eff', 5)], 'Epic', 3, 85)[1])
        self.assertFalse(score.infer_rolls([('atk', 37), ('cc', 4), ('cd', 5), ('eff', 5)], 'Epic', 0, 88)[1])
        lv90 = [('spd', 22), ('cc', 5), ('atk_pct', 8), ('cd', 7)]
        self.assertFalse(score.infer_rolls(lv90, 'Epic', 15, 90)[1])
        self.assertTrue(score.infer_rolls([('spd', 22), ('cc', 3), ('atk_pct', 8), ('cd', 7)], 'Epic', 15, 90)[1])

    def test_substats_by_rarity(self):
        self.assertEqual([score.expected_subs(r, 0) for r in ('Normal', 'Good', 'Rare', 'Heroic', 'Epic')], [0, 1, 2, 3, 4])
        steps = range(0, 16, 3)
        self.assertEqual([score.expected_subs('Heroic', e) for e in steps], [3, 3, 3, 3, 4, 4])
        self.assertEqual([score.expected_subs('Rare', e) for e in steps], [2, 2, 2, 3, 4, 4])
        self.assertEqual([score.expected_subs('Good', e) for e in steps], [1, 1, 2, 3, 4, 4])
        self.assertEqual([score.expected_subs('Normal', e) for e in steps], [0, 1, 2, 3, 4, 4])
        self.assertEqual([score.upgrades_done('Heroic', e) for e in steps], [0, 1, 2, 3, 3, 4])
        self.assertEqual([score.upgrades_done('Rare', e) for e in steps], [0, 1, 2, 2, 2, 3])
        self.assertEqual(score.upgrades_done('Epic', 15), 5)
        self.assertEqual(score.upgrades_done('Normal', 15), 1)
        self.assertEqual(score.upgrades_done('Epic', 8), 2)

    def test_infer_rolls_epic_15(self):
        subs = [('spd', 18), ('cc', 4), ('atk_pct', 7), ('cd', 6)]
        rolls, odd = score.infer_rolls(subs, 'Epic', 15, 85)
        self.assertFalse(odd)
        self.assertEqual(sum(n - 1 for n in rolls), 5)
        self.assertIn(rolls[0], (5, 6))
        self.assertEqual(rolls, [6, 1, 1, 1])

    def test_infer_rolls_spread(self):
        subs = [('spd', 12), ('cc', 9), ('cd', 13), ('hp_pct', 5)]
        rolls, odd = score.infer_rolls(subs, 'Epic', 15, 85)
        self.assertFalse(odd)
        self.assertEqual(sum(n - 1 for n in rolls), 5)
        for (stat, value), n in zip(subs, rolls):
            lo, hi = score.value_range(stat, n, 85)
            self.assertTrue(lo <= value <= hi, (stat, value, n))

    def test_infer_rolls_heroic_88(self):
        rolls, odd = score.infer_rolls([('atk_pct', 22), ('cc', 5), ('cd', 7), ('spd', 4)], 'Heroic', 12, 88)
        self.assertEqual((rolls, odd), ([4, 1, 1, 1], False))

    def test_infer_rolls_odd(self):
        self.assertTrue(score.infer_rolls([('spd', 20), ('cc', 4), ('cd', 5), ('eff', 5)], 'Epic', 0, 85)[1])
        self.assertTrue(score.infer_rolls([('spd', 3), ('cc', 4), ('cd', 5), ('eff', 5)], 'Epic', 15, 85)[1])
        self.assertEqual(score.misfits([('spd', 20), ('cc', 4), ('cd', 5), ('eff', 5)], 'Epic', 0, 85), [0])
        self.assertEqual(score.misfits([('spd', 3), ('cc', 4), ('cd', 5), ('eff', 5)], 'Epic', 15, 85), [])

    def test_infer_rolls_level_90(self):
        subs = score.reforge([('spd', 18), ('cc', 4), ('atk_pct', 7), ('cd', 6)], [6, 1, 1, 1])
        self.assertEqual(score.infer_rolls(subs, 'Epic', 15, 90), ([6, 1, 1, 1], False))

    def test_reforge_table(self):
        subs = [('atk_pct', 8), ('cd', 7), ('spd', 4), ('atk', 40)]
        self.assertEqual(score.reforge(subs, [1, 1, 1, 1]), [('atk_pct', 9), ('cd', 8), ('spd', 4), ('atk', 51)])
        self.assertEqual([score.reforge_bonus('eff', n) for n in range(1, 7)], [1, 3, 4, 5, 7, 8])
        self.assertEqual([score.reforge_bonus('cd', n) for n in range(1, 7)], [1, 2, 3, 4, 6, 7])
        self.assertEqual([score.reforge_bonus('cc', n) for n in range(1, 7)], [1, 2, 3, 4, 5, 6])
        self.assertEqual([score.reforge_bonus('spd', n) for n in range(1, 7)], [0, 1, 2, 3, 4, 4])
        self.assertEqual([score.reforge_bonus(s, 3) for s in ('atk', 'def', 'hp')], [33, 27, 168])

    def test_simulate_is_repeatable(self):
        subs = [('spd', 4), ('cc', 5), ('cd', 6), ('atk_pct', 8)]
        a = score.simulate('hp', subs, 'Epic', 3, 85, seed=1)
        self.assertTrue((a == score.simulate('hp', subs, 'Epic', 3, 85, seed=1)).all())
        self.assertEqual(len(a), 5000)
        self.assertTrue((a[:-1] <= a[1:]).all())
        self.assertGreater(a.min(), score.game_score('hp', subs, 85, 3))

    def test_simulate_matches_final_score(self):
        subs = [('spd', 4), ('cc', 5), ('cd', 6), ('atk', 40)]
        for level in (85, 88):
            sim = score.simulate('hp', subs, 'Epic', 9, level, trials=300, seed=3)
            stat, value, count = score.roll_out('hp', subs, 'Epic', 9, level, trials=300, seed=3)
            want = sorted(score.final_score('hp', [(score.STATS[s], v) for s, v in zip(st, va)], list(co), level, 15)
                          for st, va, co in zip(stat, value, count))
            self.assertEqual(list(sim), want, level)

    def test_simulate_adds_new_substats(self):
        a = score.simulate('spd', [('spd', 4)], 'Good', 0, 88, trials=2000)
        self.assertEqual(len(a), 2000)
        b = score.simulate('hp', [], 'Normal', 0, 85, trials=2000)
        self.assertGreater(b.min(), 0)
        stat, value, count = score.roll_out('spd', [('cc', 4)], 'Good', 0, 88, trials=2000)
        self.assertFalse((stat[:, 1:] == score.STATS.index('spd')).any())
        self.assertTrue(all(len(set(row)) == 4 for row in stat))
        self.assertTrue((value > 0).all())

    def test_new_substats_come_last(self):
        stat, value, count = score.roll_out('atk', [('spd', 4), ('cc', 4), ('cd', 5)], 'Heroic', 0, 85, trials=3000)
        self.assertEqual(set(count[:, 3]), {1, 2})
        self.assertAlmostEqual((count[:, 3] == 2).mean(), 0.25, delta=0.04)
        self.assertEqual(set(count.sum(axis=1)), {8})
        self.assertFalse((stat == score.STATS.index('atk')).any())
        self.assertTrue(all(len(set(row)) == 4 for row in stat))
        stat, value, count = score.roll_out('hp', [('spd', 4), ('cc', 4)], 'Rare', 0, 85, trials=3000)
        self.assertTrue((count[:, 2:] <= 2).all() and (count[:, 2:].sum(axis=1) <= 3).all())
        self.assertEqual(set(count.sum(axis=1)), {7})
        stat, value, count = score.roll_out('hp', [('spd', 3)], 'Good', 0, 85, trials=3000)
        self.assertTrue((count[:, 0] >= 2).all())
        self.assertTrue((count[:, 1:] <= 2).all())
        self.assertEqual(set(count.sum(axis=1)), {6})
        stat, value, count = score.roll_out('atk', [('spd', 10), ('cc', 5), ('cd', 6)], 'Heroic', 6, 85, trials=2000)
        self.assertEqual(set(count[:, 3]), {1, 2})
        self.assertEqual(set(count.sum(axis=1)), {8})

    def test_simulate_uses_roll_chances(self):
        subs = [('spd', 18), ('cc', 4), ('cd', 6), ('eff', 6)]
        a = score.simulate('atk_pct', subs, 'Epic', 12, 88, trials=20000)
        self.assertAlmostEqual(score.chance(a, 90), 0.25 * (0.00498 + 0.25 + 0.2 + 0.2), delta=0.01)
        self.assertEqual(score.chance(a, 92), 0)
        self.assertEqual((a.min(), a.max()), (85, 91))

    def test_simulate_at_15_is_one_value(self):
        subs = [('spd', 18), ('cc', 4), ('atk_pct', 7), ('cd', 6)]
        a = score.simulate('hp', subs, 'Epic', 15, 85)
        self.assertEqual(len(a), 1)
        self.assertEqual(a[0], score.game_score('hp', score.reforge(subs, [6, 1, 1, 1]), 90, 15))
        self.assertEqual(a[0], 94)
        self.assertEqual(score.simulate('hp', subs, 'Epic', 15, 88)[0], score.game_score('hp', subs, 88, 15))

    def test_simulate_is_fast(self):
        start = time.perf_counter()
        score.simulate('hp', [], 'Normal', 0, 85)
        score.simulate('hp', [('spd', 3), ('cc', 4), ('cd', 5), ('eff', 6)], 'Epic', 0, 85)
        self.assertLess(time.perf_counter() - start, 0.15)

    def test_chance_and_advice(self):
        a = score.simulate('hp', [('spd', 3), ('cc', 4), ('cd', 5), ('eff', 6)], 'Epic', 0, 85)
        chances = [score.chance(a, x) for x in range(0, 120, 5)]
        self.assertTrue(all(x >= y for x, y in zip(chances, chances[1:])))
        self.assertEqual(chances[0], 1)
        self.assertEqual(score.chance(a, 999), 0)
        self.assertLessEqual(score.percentile(a, 10), score.percentile(a, 50))
        self.assertEqual([score.advise(p) for p in (90, 50, 49, 20, 19)],
                         [score.KEEP, score.KEEP, score.MAYBE, score.MAYBE, score.STOP])

    def test_chance_is_exact(self):
        self.assertEqual(score.chance(np.arange(5000.0), 4000), 0.2)

    def test_slot_restrictions_in_simulation(self):
        stat, _, _ = score.roll_out('atk', [('spd', 4)], 'Good', 0, 85, trials=1000, seed=5, slot='weapon')
        self.assertFalse((stat == score.STATS.index('def')).any())
        self.assertFalse((stat == score.STATS.index('def_pct')).any())
        stat, _, _ = score.roll_out('def', [('spd', 4)], 'Good', 0, 85, trials=1000, seed=5, slot='armor')
        self.assertFalse((stat == score.STATS.index('atk')).any())
        self.assertFalse((stat == score.STATS.index('atk_pct')).any())
        self.assertTrue(score.is_flat_right_main('necklace', 'atk'))
        self.assertTrue(score.is_flat_right_main('ring', 'hp'))
        self.assertTrue(score.is_flat_right_main('boots', 'def'))
        self.assertFalse(score.is_flat_right_main(None, 'atk'))
        self.assertFalse(score.is_flat_right_main('weapon', 'atk'))

    def test_roll_efficiency(self):
        lo_subs = [('atk_pct', 4), ('def_pct', 4), ('hp_pct', 4), ('eff', 4)]
        hi_subs = [('atk_pct', 8), ('def_pct', 8), ('hp_pct', 8), ('spd', 4)]
        self.assertEqual(score.roll_efficiency(lo_subs, [1, 1, 1, 1], 'Epic', 85), 0)
        self.assertEqual(score.roll_efficiency(hi_subs, [1, 1, 1, 1], 'Epic', 85), 100)
        # Modified substat is excluded from efficiency calculation.
        mixed = [('atk_pct', 8), ('def_pct', 8), ('hp_pct', 8), ('atk', 22)]
        self.assertEqual(score.roll_efficiency(mixed, [1, 1, 1, 1], 'Epic', 85, mod_index=3), 100)

    def test_archetype_and_synergy(self):
        dps = score.archetype_analysis('cd', [('atk_pct', 20), ('cc', 12), ('cd', 14), ('spd', 8)],
                                       slot='necklace', gear_set='Destruction')
        self.assertEqual((dps['best'], dps['synergy'], dps['set_clash']), ('dps', 'high', False))
        sup = score.archetype_analysis('hp_pct', [('hp_pct', 18), ('def_pct', 14), ('res', 18), ('spd', 8)],
                                       slot='ring', gear_set='Resist')
        self.assertEqual((sup['best'], sup['synergy'], sup['set_clash']), ('support', 'high', False))
        clash = score.archetype_analysis('hp_pct', [('hp_pct', 18), ('def_pct', 14), ('res', 18), ('spd', 8)],
                                         slot='ring', gear_set='Destruction')
        self.assertEqual((clash['set_clash'], clash['synergy']), (True, 'low'))
        flat_r = score.archetype_analysis('atk', [('atk_pct', 12), ('cc', 10), ('cd', 14), ('spd', 8)], slot='ring')
        self.assertTrue(flat_r['flat_right'])
        no_slot = score.archetype_analysis('atk', [('atk_pct', 12), ('cc', 10), ('cd', 14), ('spd', 8)], slot=None)
        self.assertFalse(no_slot['flat_right'])

    def test_simulate_speed(self):
        high = score.simulate_speed('hp', [('spd', 4), ('cc', 4), ('cd', 5), ('atk_pct', 6)],
                                    'Epic', 0, 85, target_speed=17, trials=1000, seed=0)
        low = score.simulate_speed('hp', [('spd', 2), ('cc', 4), ('cd', 5), ('atk_pct', 6)],
                                   'Epic', 0, 85, target_speed=17, trials=1000, seed=0)
        self.assertIsNotNone(high)
        self.assertEqual(high['max_speed'], 28)
        self.assertGreater(high['chance'], low['chance'])
        self.assertIsNone(score.simulate_speed('hp', [('cc', 4), ('cd', 5), ('atk_pct', 6), ('eff', 6)],
                                               'Epic', 0, 85, target_speed=17))
        self.assertIsNone(score.simulate_speed('hp', [('spd', 20), ('cc', 4), ('cd', 5), ('atk_pct', 6)],
                                               'Epic', 15, 85, target_speed=17))

    def test_suggest_mod_and_mod_infer(self):
        # 3 strong DPS lines + 1-roll Effectiveness -> suggests replacing Effectiveness with Speed.
        subs = [('atk_pct', 28), ('cc', 14), ('cd', 15), ('eff', 6)]
        rolls = [4, 2, 2, 1]
        ms = score.suggest_mod('hp', subs, rolls, 85, slot='helmet', gear_set='Speed')
        self.assertIsNotNone(ms)
        self.assertEqual((ms['old_stat'], ms['new_stat'], ms['rolls'], ms['archetype']), ('eff', 'spd', 1, 'dps'))
        # Already modified -> no second suggestion.
        self.assertIsNone(score.suggest_mod('hp', subs, rolls, 85, mod_index=3))
        # Heavily rolled off-stat (3 rolls) -> not suggested.
        self.assertIsNone(score.suggest_mod('hp', [('atk_pct', 14), ('cc', 9), ('cd', 10), ('eff', 22)],
                                            [2, 2, 2, 3], 85))
        # All 4 lines already synergize -> no suggestion.
        self.assertIsNone(score.suggest_mod('hp', [('atk_pct', 16), ('cc', 12), ('cd', 14), ('spd', 10)],
                                            [3, 2, 2, 2], 85))
        # Modified Lv90 line (Lesser gem low roll 3% on CC) is accepted when mod_index is set.
        mod_lv90 = [('spd', 22), ('cc', 3), ('atk_pct', 8), ('cd', 7)]
        self.assertTrue(score.infer_rolls(mod_lv90, 'Epic', 15, 90)[1])
        self.assertFalse(score.infer_rolls(mod_lv90, 'Epic', 15, 90, mod_index=1)[1])


class Evaluate(unittest.TestCase):
    def setUp(self):
        i18n.set_language('en')

    def test_incomplete_and_bad(self):
        self.assertEqual(app.evaluate(item(main=None, subs=[('spd', 4)]), 60)['state'], 'incomplete')
        self.assertEqual(app.evaluate(item(main=None, subs=[('spd', 4), ('cc', 4)]), 60)['hint'], ('hint_fill', {'n': 4}))
        self.assertEqual(app.evaluate(item(subs=[('spd', 4), ('cc', 4)]), 60)['hint'], ('hint_fill_subs', {'n': 4}))
        got = app.evaluate(item(subs=[('spd', 4), ('spd', 3), ('cc', 4), ('cd', 5)]), 60)
        self.assertEqual((got['hint'][0], got['marks']), ('hint_same', {'stat0', 'stat1'}))
        got = app.evaluate(item(main='spd', subs=[('spd', 4)]), 60)
        self.assertEqual((got['hint'][0], got['marks']), ('hint_same', {'stat0', 'main'}))
        got = app.evaluate(item(rarity='Rare', subs=[('spd', 4), ('cc', 4), ('cd', 5)]), 60)
        self.assertEqual((got['state'], got['hint']), ('bad', ('hint_too_many', {'rarity': 'Rare', 'enhance': 0, 'n': 2})))
        self.assertEqual(got['marks'], {'rarity', 'enhance'})
        stray = item(rarity='Rare', main='hp', subs=[('spd', 4), ('cc', 4)])
        stray['subs'][2] = {'stat': None, 'value': 5}
        self.assertEqual(app.evaluate(stray, 60)['hint'], ('hint_pick_stat', {}))

    def test_too_many_one_substat(self):
        for rarity, enhance in (('Good', 0), ('Normal', 3)):
            got = app.evaluate(item(rarity=rarity, enhance=enhance, main='hp', subs=[('spd', 4), ('cc', 4)]), 60)
            self.assertEqual(got['hint'][0], 'hint_too_many_one')
            self.assertEqual(i18n.t(got['hint'][0], **got['hint'][1]), f'A {rarity} item at +{enhance} has 1 substat.')

    def test_level_90_is_15(self):
        got = app.evaluate(item(level=90, enhance=3, subs=[('spd', 22), ('cc', 5), ('atk_pct', 8), ('cd', 7)]), 60)
        self.assertEqual((got['state'], got['enhance'], got['odd']), ('ok', 15, False))
        self.assertNotIn('sim', got)
        self.assertNotIn('reforged', got)

    def test_middle_levels(self):
        cases = [('Heroic', 3, [('spd', 6), ('cc', 4), ('atk_pct', 6)]),
                 ('Heroic', 6, [('spd', 10), ('cc', 5), ('cd', 6)]),
                 ('Heroic', 9, [('spd', 12), ('cc', 5), ('cd', 6)]),
                 ('Rare', 3, [('spd', 6), ('cc', 4)]),
                 ('Rare', 6, [('spd', 8), ('cc', 4)]),
                 ('Rare', 9, [('spd', 8), ('cc', 4), ('cd', 5)]),
                 ('Good', 3, [('spd', 6)]),
                 ('Good', 6, [('spd', 6), ('cc', 4)])]
        for rarity, enhance, subs in cases:
            got = app.evaluate(item(rarity=rarity, enhance=enhance, subs=subs), 60)
            self.assertEqual((got['state'], got['odd']), ('ok', False), (rarity, enhance))
            self.assertIn(got['advice'], (score.KEEP, score.MAYBE, score.STOP))
        got = app.evaluate(item(rarity='Heroic', enhance=12, subs=[('spd', 12), ('cc', 5), ('cd', 6)]), 60)
        self.assertEqual(got['hint'], ('hint_fill_subs', {'n': 4}))

    def test_impossible_values(self):
        got = app.evaluate(item(enhance=15, main='hp', subs=[('spd', 4), ('cc', 4), ('cd', 5), ('eff', 5)]), 20)
        self.assertEqual((got['state'], got['odd']), ('ok', True))
        self.assertEqual(got['hint'], ('hint_odd', {'level': 85, 'rarity': 'Epic', 'enhance': 15}))
        self.assertEqual(got['marks'], {'enhance'})
        for key in ('verdict', 'final', 'reforged', 'sim', 'chance', 'advice'):
            self.assertNotIn(key, got)
        self.assertEqual(got['rolls'], {})
        for rarity, subs in (('Epic', [('spd', 18), ('cc', 4), ('atk_pct', 7), ('cd', 6)]),
                             ('Heroic', [('spd', 12), ('cc', 4), ('cd', 6)])):
            got = app.evaluate(item(rarity=rarity, enhance=0, main='hp', subs=subs), 60)
            self.assertEqual(got['hint'], ('hint_odd', {'level': 85, 'rarity': rarity, 'enhance': 0}), rarity)
            self.assertEqual(got['marks'], {'enhance'}, rarity)
            self.assertNotIn('advice', got)
            self.assertEqual(i18n.t(got['hint'][0], **got['hint'][1]),
                             f'These values do not fit a level 85 {rarity} item at +0; check the enhancement and the values.')
        got = app.evaluate(item(enhance=0, main='hp', subs=[('spd', 40), ('cc', 4), ('atk_pct', 7), ('cd', 6)]), 60)
        self.assertEqual(got['hint'], ('hint_odd_stat', {'level': 85, 'rarity': 'Epic', 'enhance': 0, 'stat': 'Speed',
                                                         'value': '40'}))
        self.assertEqual(got['marks'], {'value0'})
        self.assertEqual(i18n.t(got['hint'][0], **got['hint'][1]), 'Speed 40 does not fit a level 85 Epic item at +0; check it.')
        got = app.evaluate(item(level=90, main='hp', subs=[('spd', 5), ('cc', 4), ('atk_pct', 5), ('cd', 5)]), 60)
        self.assertEqual((got['hint'][0], got['marks']), ('hint_odd_reforged', {'value0', 'value1', 'value2', 'value3'}))
        self.assertNotIn('verdict', got)

    def test_other_enhancement_needs_same_substat_count(self):
        for subs in ([('hp_pct', 40), ('atk', 40), ('cd', 6)], [('spd', 20), ('cc', 4), ('cd', 6)]):
            for enhance in range(12):
                got = app.evaluate(item(rarity='Heroic', enhance=enhance, main='hp', subs=subs), 60)
                self.assertEqual((got['hint'][0], got['marks']), ('hint_odd_stat', {'value0'}), (subs[0], enhance))
        got = app.evaluate(item(rarity='Heroic', main='hp', subs=[('hp_pct', 40), ('atk', 40), ('cd', 6)]), 60)
        self.assertEqual(i18n.t(got['hint'][0], **got['hint'][1]),
                         'Health % 40 does not fit a level 85 Heroic item at +0; check it.')

    def test_values_that_fit_no_enhancement(self):
        subs = [('spd', 16), ('cc', 14), ('cd', 22), ('hp_pct', 13)]
        got = app.evaluate(item(enhance=15, subs=subs), 60)
        self.assertEqual((got['state'], got['odd']), ('ok', True))
        self.assertEqual(got['hint'], ('hint_odd_reforged', {'level': 85, 'rarity': 'Epic', 'enhance': 15}))
        self.assertEqual(got['marks'], {'value0', 'value1', 'value2', 'value3'})
        self.assertEqual(i18n.t(got['hint'][0], **got['hint'][1]), 'These values do not fit a level 85 Epic item; check them.')
        for key in ('verdict', 'final', 'reforged', 'sim', 'chance', 'advice'):
            self.assertNotIn(key, got)
        for enhance in range(score.MAX_ENHANCE + 1):
            marks = app.evaluate(item(enhance=enhance, subs=subs), 60)['marks']
            self.assertTrue(marks and all(m.startswith('value') for m in marks), (enhance, marks))

    def test_advice_follows_shown_percent(self):
        subs = [('spd', 3), ('cc', 4), ('cd', 5), ('eff', 6)]
        for hits, total, shown, advice in ((196, 1000, '20%', score.MAYBE), (194, 1000, '19%', score.STOP),
                                           (1000, 5000, '20%', score.MAYBE), (2476, 5000, '50%', score.KEEP),
                                           (2474, 5000, '49%', score.MAYBE), (1, 1000, '<1%', score.STOP),
                                           (998, 1000, '>99%', score.KEEP)):
            sims = np.array([50.0] * (total - hits) + [80.0] * hits)
            with mock.patch.object(score, 'simulate', return_value=sims):
                got = app.evaluate(item(main='hp', subs=subs), 70)
            self.assertEqual((got['pct'], got['advice']), (shown, advice), (hits, total))

    def test_slot_validation_and_missing_hints(self):
        bad_main = app.evaluate(item(slot='weapon', main='def', subs=[('spd', 4)]), 85)
        self.assertEqual((bad_main['state'], bad_main['hint'][0], bad_main['marks']),
                         ('bad', 'hint_slot_main', {'slot', 'main'}))
        bad_sub = app.evaluate(item(slot='armor', main='def', subs=[('atk_pct', 6)]), 85)
        self.assertEqual((bad_sub['state'], bad_sub['hint'][0], bad_sub['marks']),
                         ('bad', 'hint_slot_sub', {'slot', 'stat0'}))
        self.assertEqual(app.evaluate(item(main=None, subs=[('spd', 4), ('cc', 4), ('cd', 5), ('eff', 6)]), 85)['hint'],
                         ('hint_fill_main', {'n': 4}))
        self.assertEqual(app.evaluate(item(rarity='Good', enhance=0, main=None, subs=[]), 85)['hint'],
                         ('hint_fill_one', {'n': 1}))
        self.assertEqual(app.evaluate(item(rarity='Good', enhance=0, main='hp', subs=[]), 85)['hint'],
                         ('hint_fill_subs_one', {'n': 1}))
        no_target = app.evaluate(item(main='hp', subs=[('spd', 4), ('cc', 4), ('cd', 5), ('eff', 6)]), None)
        self.assertEqual(no_target['state'], 'ok')
        self.assertNotIn('advice', no_target)
        self.assertNotIn('chance', no_target)


class Inventory(unittest.TestCase):
    def test_private_images(self):
        import build_assets
        reader = inventory.Reader()
        samples = list(build_assets.samples())
        if not samples:
            self.skipTest('Private inventory captures missing')
        for path, truth in samples:
            with self.subTest(path=path.name):
                frame = build_assets.load(path)
                if truth.level not in score.LEVELS:
                    self.assertFalse(truth.valid())
                    self.assertIsNone(reader.read(frame))
                else:
                    self.assertEqual(reader.read(frame), truth)
                    self.assertTrue(truth.valid())
        for tool, screen in [
            ('idle-forge', 'main'),
            ('idle-forge', 'storage'),
            ('secret-shop', 'shop_bottom'),
            ('secret-shop', 'shop_top'),
            ('auto-repeat-battle', 'battle'),
            ('auto-repeat-battle', 'stage_info'),
            ('auto-repeat-battle', 'lobby'),
            ('draft-helper', 'draft'),
            ('draft-helper', 'pick'),
            ('auto-labyrinth', 'map'),
            ('auto-labyrinth', 'battle'),
            ('auto-labyrinth', 'lobby'),
        ]:
            path = build_assets.ROOT.parent / tool / 'calib/epic_seven_1.0.1057' / (screen + '_1280x720.png')
            if path.exists():
                self.assertIsNone(reader.read(build_assets.load(path)), str(path))

    def test_item_is_read_at_every_landscape_ratio(self):
        """No real Inventory picture exists off 16:9: real 16:9 ones are placed where the game can draw the panel."""
        import build_assets
        samples = list(build_assets.samples())
        if not samples:
            self.skipTest('Private inventory captures missing')
        reader, rng = inventory.Reader(), np.random.default_rng(1)
        for path, truth in samples:
            frame = build_assets.load(path)
            expected = truth if truth.level in score.LEVELS else None
            h, w = frame.shape[:2]
            for name, ratio in RATIOS.items():
                if ratio < 16 / 9:
                    size, places = (round(w / ratio), w), {'middle': 0, '1 px up': 0, '1 px down': 0}
                else:
                    size = h, round(h * ratio)
                    drawn = min(size[1], round(h * 1184 / 540))
                    places = {'middle': (size[1] - w) // 2, 'right': size[1] - (size[1] - drawn) // 2 - w}
                    places['1 px left'] = places['middle'] - 1
                for place, x in places.items():
                    screen, y = rng.integers(0, 60, (*size, 3), np.uint8), (size[0] - h) // 2 + {'1 px up': -1, '1 px down': 1}.get(place, 0)
                    screen[y:y + h, x:x + w] = frame
                    with self.subTest(path=path.name, ratio=name, place=place):
                        self.assertEqual(reader.read(screen), expected)

    def test_cuts_are_16x9_and_a_16x9_picture_stays_untouched(self):
        for w, h in ((960, 540), (1280, 720), (1374, 773), (1625, 914), (1920, 1080)):
            frame = np.zeros((h, w, 3), np.uint8)
            found = list(inventory.contents(frame))
            self.assertEqual(len(found), 1)
            self.assertIs(found[0], frame)
            self.assertEqual(inventory.content_width(w, h), w)
        for w, h, cuts, content in ((1440, 1080, 3, 1440), (1280, 1024, 3, 1280), (1080, 1080, 3, 1080), (1512, 1080, 3, 1512),
                                    (1726, 1080, 3, 1726), (2160, 1080, 5, 1920), (2400, 1080, 6, 1920), (3840, 1080, 6, 1920),
                                    (1680, 720, 6, 1280), (1920, 540, 6, 960)):
            with self.subTest(size=(w, h)):
                found = list(inventory.contents(np.zeros((h, w, 3), np.uint8)))
                self.assertEqual(len(found), cuts)
                self.assertTrue(all(inventory.canon(cut) is not None for cut in found))
                self.assertEqual(inventory.content_width(w, h), content)

    def test_decoupled_title_reads_unseen_combo(self):
        import build_assets
        samples = list(build_assets.samples())
        if not samples:
            self.skipTest('Private inventory captures missing')
        reader = inventory.Reader()
        rarity_tmpls, slot_tmpls = [], []
        for path, item in samples:
            if (item.rarity, item.slot) == ('Rare', 'ring'):
                continue
            words = inventory.split_title_words(inventory.regions(build_assets.load(path), reader.label)['title'])
            if len(words) >= 2:
                rarity_tmpls.append((item.rarity, words[-2][4]))
                slot_tmpls.append((item.slot, words[-1][4]))
        reader.groups['rarity'] = rarity_tmpls
        reader.groups['slot'] = slot_tmpls
        ring4_path, truth = next((p, t) for p, t in samples if p.name.startswith('inventory_ring_4_'))
        self.assertEqual(reader.read(build_assets.load(ring4_path)), truth)

    def test_unseen_set_keeps_verified_item(self):
        import build_assets
        samples = list(build_assets.samples())
        if not samples:
            self.skipTest('Private inventory captures missing')
        reader = inventory.Reader()
        reader.groups['set'] = [(k, v) for k, v in reader.groups['set'] if k != 'Hit']
        reader.set_icons = [(k, b, m) for k, b, m in reader.set_icons if k != 'Hit']
        ring4_path, truth = next((p, t) for p, t in samples if p.name.startswith('inventory_ring_4_'))
        self.assertEqual(reader.read(build_assets.load(ring4_path)), truth._replace(gear_set=None))

    def test_scaled_badge_reads_hidden_digits(self):
        import build_assets
        samples = list(build_assets.samples())
        if not samples:
            self.skipTest('Private inventory captures missing')
        reader = inventory.Reader()
        base = [(k, v) for k, v in reader.groups['badge'] if k not in ('4', '5')]
        for digit in ('4', '5'):
            glyphs = [v for k, v in reader.groups['glyph'] if k == digit]
            base.extend((digit, inventory.scale_glyph_for_badge(v)) for v in glyphs[:6])
        reader.badge = inventory.BadgeReader(base)
        for prefix, expected in (('inventory_helmet_3_', 4), ('inventory_weapon_3_', 15)):
            path, truth = next((p, t) for p, t in samples if p.name.startswith(prefix))
            self.assertEqual(reader.read(build_assets.load(path)), truth)
            self.assertEqual(truth.enhance, expected)
        self.assertIsNone(reader.badge.read(np.zeros((18, 34), np.uint8)))
        self.assertIsNone(reader.badge.read(np.full((18, 34), 255, np.uint8)))

    def test_pair_rejects_changes_and_bad_scores(self):
        gear = inventory.Reading(85, 'Rare', 0, 'ring', 'Hit', 'eff', 12,
                                 [['def', 27], ['hp_pct', 5]], 13, None, False, False)
        window = mock.Mock(count=1)
        window.minimized.return_value = False
        window.capture_client.return_value = np.zeros((540, 960, 3), np.uint8)
        for first, second, expected in [(gear, gear, gear), (gear, gear._replace(locked=True), None),
                                        (gear._replace(points=14), gear, None), (None, gear, None)]:
            with mock.patch.object(inventory.time, 'sleep') as wait:
                self.assertEqual(inventory.read_pair(window, mock.Mock(side_effect=[first, second])), expected)
                wait.assert_called_once_with(.15)
        window.count = 2
        window.capture_client.reset_mock()
        self.assertIsNone(inventory.read_pair(window, mock.Mock()))
        window.capture_client.assert_not_called()


class GameWin(unittest.TestCase):
    def test_bluestacks_find_capture_waiting_and_close(self):
        win = gamewin.BlueStacksWindow()
        self.assertEqual(win.waiting(), 'read_emu_wait')
        with mock.patch.object(_common.adb_game, 'detect_emulators', return_value=[]):
            self.assertFalse(win.find())
            self.assertEqual(win.problem, 'adb_no_emulator')
            self.assertEqual(win.waiting(), 'read_emu_wait')

        fake_adb = mock.Mock()
        fake_adb.find.return_value = False
        fake_adb.problem = 'adb_off_bluestacks'
        with mock.patch.object(_common.adb_game, 'detect_emulators', return_value=[{'name': 'BlueStacks'}]), \
                mock.patch.object(_common.adb_game, 'AdbGame', return_value=fake_adb):
            self.assertFalse(win.find())
            self.assertEqual(win.waiting(), 'read_emu_adb_off')
            fake_adb.find.assert_called_once_with(emulators=[{'name': 'BlueStacks'}], require_known_owner=True)

        fake_adb.find.return_value = True
        fake_adb.problem = None
        fake_adb.alive.return_value = True
        sample = np.zeros((720, 1280, 3), np.uint8)
        fake_adb.capture_native.return_value = sample
        with mock.patch.object(_common.adb_game, 'detect_emulators', return_value=[{'name': 'BlueStacks'}]):
            self.assertTrue(win.find())
        self.assertTrue(win.alive())
        self.assertIs(win.capture(), sample)

        fake_adb.capture_native.return_value = None
        fake_adb.capture_raw.assert_not_called()
        fake_adb.minimized.return_value = True
        self.assertIsNone(win.capture())
        self.assertEqual(win.problem, 'minimized')
        self.assertTrue(win.alive())

        fake_adb.minimized.return_value = False
        self.assertIsNone(win.capture())
        self.assertEqual(win.problem, 'capture_failed')
        self.assertFalse(win.alive())
        fake_adb.close.assert_called_once()

    def test_capture_pair_supports_emulator_and_min_width(self):
        emu = mock.Mock(spec=['find', 'capture', 'waiting', 'close'])
        emu.find.return_value = False
        emu.waiting.return_value = 'read_emu_adb_off'
        self.assertEqual(inventory.capture_pair(emu), 'read_emu_adb_off')
        emu.find.return_value = True
        emu.capture.return_value = np.zeros((540, 960, 3), np.uint8)
        self.assertEqual(inventory.capture_pair(emu, min_width=1280, small_key='read_bulk_small'), 'read_bulk_small')
        frame = np.zeros((720, 1280, 3), np.uint8)
        emu.capture.side_effect = [frame, frame]
        with mock.patch.object(inventory.time, 'sleep') as wait:
            first, second = inventory.capture_pair(emu, min_width=1280, small_key='read_bulk_small')
            wait.assert_called_once_with(.15)
        self.assertIs(first, frame)
        self.assertIs(second, frame)
        for size, key in (((540, 1280), 'read_bulk_small'), ((500, 1920), 'read_small')):
            emu.capture.side_effect = [np.zeros((*size, 3), np.uint8)]
            self.assertEqual(inventory.capture_pair(emu, min_width=1280 if 'bulk' in key else 960, small_key=key), key)

    def test_bulk_size_counts_the_16x9_part_of_the_screen(self):
        none = mock.Mock(ready=True, **{'read.return_value': None})
        for w, h, expected in ((1280, 720, 'read_failed'), (1280, 1024, 'read_failed'), (1680, 720, 'read_failed'),
                               (1280, 540, 'read_bulk_small'), (1920, 540, 'read_bulk_small'), (1080, 1080, 'read_bulk_small')):
            shown = mock.Mock(cfg={'source': 'emulator', 'mode': 'bulk'}, reader=none, bulk_reader=none, enhance_reader=none)
            emu = mock.Mock(spec=['find', 'capture', 'waiting', 'close'])
            emu.capture.return_value = np.zeros((h, w, 3), np.uint8)
            with self.subTest(size=(w, h)), mock.patch.object(app.gamewin, 'open_source', return_value=emu), \
                    mock.patch.object(inventory.time, 'sleep'):
                self.assertEqual(app.App.capture_item(shown), expected)


class Bulk(unittest.TestCase):
    def test_unit_digit_level_resolution(self):
        subs = [('spd', 4), ('cc', 5), ('cd', 6), ('atk_pct', 8)]
        pts85 = score.game_score('hp', subs, 85, 3)
        pts88 = score.game_score('hp', subs, 88, 3)
        self.assertEqual(
            bulk.resolve_level_from_unit_digit('5', 'hp', 3, score.main_shown('hp', 85, 3), subs, pts85), 85)
        self.assertEqual(
            bulk.resolve_level_from_unit_digit('8', 'hp', 3, score.main_shown('hp', 88, 3), subs, pts88), 88)
        self.assertIsNone(
            bulk.resolve_level_from_unit_digit('5', 'hp', 3, score.main_shown('hp', 85, 3), subs, pts85,
                                               allowed_levels=(88, 90)))
        self.assertIsNone(
            bulk.resolve_level_from_unit_digit('5', 'hp', 3, score.main_shown('hp', 85, 3), subs, pts85 + 1))
        self.assertIsNone(
            bulk.resolve_level_from_unit_digit('0', 'hp', 12, score.main_shown('hp', 90, 15), subs,
                                               score.game_score('hp', subs, 90, 15)))
        subs90 = [('spd', 18), ('cc', 5), ('cd', 7), ('atk_pct', 8)]
        pts90 = score.game_score('hp', subs90, 90, 15)
        self.assertEqual(
            bulk.resolve_level_from_unit_digit('0', 'hp', 15, score.main_shown('hp', 90, 15), subs90, pts90), 90)

    def test_bulk_cell_grid_and_enhance_validation(self):
        subs = [('spd', 6), ('hp_pct', 8), ('def', 28)]
        pts = score.game_score('hp', subs, 85, 4)
        cell = bulk.BulkCell(0, 85, 'Heroic', 4, 'hp', score.main_shown('hp', 85, 4), subs,
                             [2, 1, 1], [3, 0, 0], pts, slot='helmet', gear_set='Critical', sub4_locked=True)
        self.assertTrue(cell.valid())
        grid = bulk.BulkGrid((cell,) + (None,) * (bulk.GRID_SLOTS - 1))
        self.assertTrue(grid.valid())
        self.assertFalse(bulk.BulkGrid((None,) * bulk.GRID_SLOTS).valid())
        self.assertFalse(cell._replace(sub4_locked=False).valid())
        self.assertFalse(cell._replace(rolls=[1, 2, 1]).valid())

        enh = bulk.EnhanceReading(85, 'Heroic', 4, 'helmet', 'Critical', 'hp',
                                  score.main_shown('hp', 85, 4), subs, [2, 1, 1], [3, 0, 0], pts,
                                  None, False, False)
        self.assertTrue(enh.valid())
        self.assertFalse(enh._replace(rolls=[1, 1, 2]).valid())

    def test_evaluate_uses_exact_rolls_and_real_enhance(self):
        # At +10 with 4 subs, exact rolls override inferred split and score uses real +10 main stat.
        subs = [('cd', 5), ('hp_pct', 7), ('def_pct', 15), ('hp', 545)]
        it = item(level=85, rarity='Epic', enhance=9, main='def', subs=subs, slot='armor', gear_set='Counter')
        view = app.evaluate(it, 85, exact_rolls=[1, 1, 2, 3], real_enhance=10)
        self.assertEqual(view['state'], 'ok')
        self.assertFalse(view['odd'])
        self.assertTrue(view['exact_rolls'])
        self.assertEqual(view['enhance'], 10)
        self.assertEqual(view['rolls'], {0: 1, 1: 1, 2: 2, 3: 3})
        self.assertEqual(view['score'], score.game_score('def', subs, 85, 10))

    def test_all_24_set_icons_bundled(self):
        expected = set(score.SETS)
        self.assertEqual(len(expected), 24)
        for reader in (inventory.Reader(), bulk.BulkReader(), bulk.EnhanceReader()):
            self.assertEqual({k for k, _, _ in reader.set_icons}, expected)

    def test_mod_gem_preview_and_roll_quality(self):
        subs = [('atk_pct', 14), ('cc', 5), ('cd', 12), ('eff', 6)]
        # Exact Fribbels Lv 85 unreforged Lesser/Greater ranges for Speed on 1-roll line (u=0).
        pv85 = score.mod_preview('hp', subs, [2, 1, 2, 1], 85, 15, 3, 'spd')
        self.assertEqual((pv85['lesser'], pv85['greater']), ((2, 3), (2, 4)))
        self.assertFalse(pv85['heavy_penalty'])
        self.assertIn('reforged_greater', pv85)
        self.assertEqual(pv85['reforged_greater'], (2, 4))
        # Lv 90 reforged Greater Attack % on 3-roll line (u=2 -> 14..18) flags heavy_penalty.
        pv90 = score.mod_preview('hp', [('atk_pct', 20), ('cc', 5), ('cd', 12), ('eff', 6)],
                                 [3, 1, 2, 1], 90, 15, 0, 'spd')
        self.assertEqual((pv90['lesser'], pv90['greater']), ((5, 7), (6, 8)))
        self.assertTrue(pv90['heavy_penalty'])
        # Duplicate or main stat rejected.
        self.assertIsNone(score.mod_preview('hp', subs, [2, 1, 2, 1], 85, 15, 3, 'hp'))
        self.assertIsNone(score.mod_preview('hp', subs, [2, 1, 2, 1], 85, 15, 3, 'cc'))

        # Roll quality tiers.
        self.assertEqual(score.roll_quality('spd', 2, 1, 85, 'Epic')['tier'], 'min')
        self.assertEqual(score.roll_quality('spd', 5, 1, 85, 'Epic')['tier'], 'max')
        self.assertEqual(score.roll_quality('cd', 5, 1, 85, 'Epic')['tier'], 'low')
        self.assertEqual(score.roll_quality('cd', 6, 1, 85, 'Epic')['tier'], 'high')
        # Consecutive +0 -> +3 roll detection.
        p0 = {'level': 88, 'rarity': 'Epic', 'enhance': 0, 'slot': 'helmet', 'set': 'Destruction', 'main': 'hp',
              'subs': [('atk_pct', 6), ('spd', 5), ('cc', 5), ('cd', 7)]}
        p3 = dict(p0, enhance=3, subs=[('atk_pct', 6), ('spd', 8), ('cc', 5), ('cd', 7)])
        lr = score.detect_last_roll(p0, p3)
        self.assertEqual((lr['stat'], lr['delta'], lr['lo'], lr['hi'], lr['tier'], lr['added']),
                         ('spd', 3, 3, 5, 'min', False))

    def test_slot_main_compat_and_newbie_notes(self):
        # Non-Speed boots shouldn't pick opener.
        arch = score.archetype_analysis('atk_pct', [('spd', 4), ('eff', 8), ('hp_pct', 8), ('def_pct', 7)],
                                        slot='boots', gear_set='Speed')
        self.assertEqual(arch['best'], 'dps')
        self.assertTrue(arch['non_spd_boots'])
        # Purple +0 non-Speed set with low synergy triggers purple rule.
        it_p = {'level': 85, 'rarity': 'Heroic', 'enhance': 0, 'slot': 'weapon', 'set': 'Hit', 'main': 'atk',
                'subs': [{'stat': 'atk_pct', 'value': 5}, {'stat': 'hp_pct', 'value': 5}, {'stat': 'res', 'value': 5}]}
        notes = [k for k, _ in score.newbie_notes(it_p, {'enhance': 0, 'score': 20, 'archetype': arch, 'advice': score.STOP})]
        self.assertIn('note_purple_rule', notes)
        # Epic +0 low start (< 26) triggers note_low_start.
        it_e = {'level': 85, 'rarity': 'Epic', 'enhance': 0, 'slot': 'weapon', 'set': 'Speed', 'main': 'atk',
                'subs': [{'stat': 'atk_pct', 'value': 4}, {'stat': 'cc', 'value': 3},
                         {'stat': 'cd', 'value': 4}, {'stat': 'eff', 'value': 4}]}
        notes_e = [k for k, _ in score.newbie_notes(it_e, {'enhance': 0, 'score': 22, 'archetype': {'useful_count': 3, 'total_subs': 4, 'flat_subs': 0}}, limit=5)]
        self.assertIn('note_low_start', notes_e)

    def test_speed_chase_rules(self):
        # 1. Owner's Lv85 Heroic +0 Speed-set Armor (Def 6%, HP 7%, Spd 3) at Target 92 / Speed 20.
        heroic_spd3 = item(level=85, rarity='Heroic', enhance=0, slot='armor', gear_set='Speed', main='def',
                           subs=[('def_pct', 6), ('hp_pct', 7), ('spd', 3)])
        v = app.evaluate(heroic_spd3, 92, 20, speed_chase=True)
        sc = v['speed_chase']
        self.assertEqual((sc['status'], sc['reason'], sc['next_step'], sc['max_speed']), ('chase', 'ok', 3, 23))
        notes = [k for k, _ in score.newbie_notes(heroic_spd3, v)]
        self.assertNotIn('note_stop_action', notes)
        self.assertNotIn('note_purple_rule', notes)

        # 2. Heroic +0 Spd 1 -> stop low_start, force_stop=True.
        v_low = app.evaluate(item(rarity='Heroic', enhance=0, slot='armor', main='def',
                                  subs=[('def_pct', 6), ('hp_pct', 7), ('spd', 1)]), 78, 17, speed_chase=True)
        self.assertEqual((v_low['speed_chase']['status'], v_low['speed_chase']['reason'], v_low['advice']),
                         ('stop', 'low_start', score.STOP))

        # 3. Heroic +0 without Speed (high score at Target 78) -> forced stop.
        v_no = app.evaluate(item(rarity='Heroic', enhance=0, slot='weapon', main='atk',
                                 subs=[('atk_pct', 8), ('cc', 5), ('cd', 7)]), 78, 17, speed_chase=True)
        self.assertEqual((v_no['speed_chase']['status'], v_no['speed_chase']['reason'],
                          v_no['speed_chase']['force_stop'], v_no['advice']),
                         ('stop', 'heroic_no_speed', True, score.STOP))
        self.assertEqual(v_no['score_advice'], score.KEEP)

        # When speed_chase=False, Heroic without Speed keeps score advice.
        v_off = app.evaluate(item(rarity='Heroic', enhance=0, slot='weapon', main='atk',
                                  subs=[('atk_pct', 8), ('cc', 5), ('cd', 7)]), 78, 17, speed_chase=False)
        self.assertNotIn('speed_chase', v_off)
        self.assertEqual(v_off['advice'], score.KEEP)

        # 4. Heroic Boots main Speed -> None.
        v_boots = app.evaluate(item(rarity='Heroic', enhance=0, slot='boots', main='spd',
                                    subs=[('hp_pct', 7), ('def_pct', 7), ('res', 7)]), 85, 17, speed_chase=True)
        self.assertNotIn('speed_chase', v_boots)

        # 5. Heroic steps: +3 hit vs miss, +6 hit, +9 hit -> +15, +12 hit (3/3) -> +15, +12 Speed added as 4th sub -> missed.
        self.assertEqual(app.evaluate(item(rarity='Heroic', enhance=3, main='def',
                                           subs=[('def_pct', 6), ('hp_pct', 7), ('spd', 7)]),
                                      85, 17)['speed_chase']['next_step'], 6)
        self.assertEqual(app.evaluate(item(rarity='Heroic', enhance=3, main='def',
                                           subs=[('def_pct', 12), ('hp_pct', 7), ('spd', 3)]),
                                      85, 17)['speed_chase']['reason'], 'missed')
        self.assertEqual(app.evaluate(item(rarity='Heroic', enhance=6, main='def',
                                           subs=[('def_pct', 6), ('hp_pct', 7), ('spd', 11)]),
                                      85, 17)['speed_chase']['next_step'], 9)
        self.assertEqual(app.evaluate(item(rarity='Heroic', enhance=9, main='def',
                                           subs=[('def_pct', 6), ('hp_pct', 7), ('spd', 15)]),
                                      85, 17)['speed_chase']['next_step'], 15)
        self.assertEqual(app.evaluate(item(rarity='Heroic', enhance=12, main='def',
                                           subs=[('def_pct', 6), ('hp_pct', 7), ('spd', 15), ('res', 6)]),
                                      85, 17)['speed_chase']['next_step'], 15)
        v_h12_late = app.evaluate(item(rarity='Heroic', enhance=12, main='def',
                                       subs=[('def_pct', 12), ('hp_pct', 13), ('res', 12), ('spd', 4)]),
                                  85, 17, exact_rolls=[2, 2, 2, 1])
        self.assertEqual((v_h12_late['speed_chase']['status'], v_h12_late['speed_chase']['reason']),
                         ('stop', 'missed'))

        # 6. Min-roll warning (avg <= 2.5 with max >= target) and below_target cutoff.
        v_warn = app.evaluate(item(rarity='Heroic', enhance=3, main='def',
                                   subs=[('def_pct', 6), ('hp_pct', 7), ('spd', 5)]),
                              85, 17, exact_rolls=[1, 1, 2])
        self.assertEqual((v_warn['speed_chase']['status'], v_warn['speed_chase']['low_roll'],
                          v_warn['speed_chase']['max_speed']), ('chase', True, 21))
        v_cut = app.evaluate(item(rarity='Heroic', enhance=6, main='def',
                                  subs=[('def_pct', 6), ('hp_pct', 7), ('spd', 6)]),
                             85, 20, exact_rolls=[1, 1, 3])
        self.assertEqual((v_cut['speed_chase']['status'], v_cut['speed_chase']['reason'], v_cut['advice']),
                         ('stop', 'below_target', score.STOP))

        # 7. Epic +0 Spd 2 -> +6; Epic +3 1 miss -> +6; Epic +6 1/2 hits -> +9; Epic +6 2 misses keeps KEEP.
        self.assertEqual(app.evaluate(item(rarity='Epic', enhance=0, main='atk',
                                           subs=[('spd', 2), ('atk_pct', 6), ('cc', 4), ('cd', 6)]),
                                      85, 17)['speed_chase']['next_step'], 6)
        v_e3 = app.evaluate(item(rarity='Epic', enhance=3, main='atk',
                                 subs=[('spd', 4), ('atk_pct', 12), ('cc', 4), ('cd', 6)]),
                            85, 17, exact_rolls=[1, 2, 1, 1])
        self.assertEqual((v_e3['speed_chase']['status'], v_e3['speed_chase']['misses'], v_e3['speed_chase']['next_step']),
                         ('chase', 1, 6))
        v_e6 = app.evaluate(item(rarity='Epic', enhance=6, main='atk',
                                 subs=[('spd', 8), ('atk_pct', 12), ('cc', 4), ('cd', 6)]),
                            85, 17, exact_rolls=[2, 2, 1, 1])
        self.assertEqual((v_e6['speed_chase']['status'], v_e6['speed_chase']['misses'], v_e6['speed_chase']['next_step']),
                         ('chase', 1, 9))
        v_e6_miss = app.evaluate(item(rarity='Epic', enhance=6, main='atk',
                                      subs=[('spd', 4), ('atk_pct', 20), ('cc', 5), ('cd', 7)]),
                                 78, 17, exact_rolls=[1, 3, 1, 1])
        self.assertEqual((v_e6_miss['speed_chase']['status'], v_e6_miss['speed_chase']['reason'],
                          v_e6_miss['speed_chase']['force_stop'], v_e6_miss['advice']),
                         ('stop', 'missed', False, score.KEEP))
        txt, _ = app.format_speed_chase(v_e6_miss['speed_chase'], v_e6_miss['advice'], numfmt.number)
        self.assertIn('Equipment Score is still high', txt)

        # 8. Rare +0 Spd 3 -> None.
        v_rare = app.evaluate(item(rarity='Rare', enhance=0, main='def',
                                   subs=[('spd', 3), ('hp_pct', 6)]), 78, 17)
        self.assertNotIn('speed_chase', v_rare)

    def test_speed_chase_ui_toggle(self):
        path = tempfile.NamedTemporaryFile(suffix='.json', delete=False).name
        a = app.App(tk.Tk(), settings=path)
        try:
            a.root.withdraw()
            self.assertTrue(a.cfg['speed_chase'])
            self.assertNotIn('disabled', a.speed_target_entry.state())
            self.assertNotIn('disabled', a.bulk_speed_entry.state())
            # Type owner's Lv85 Heroic +0 Speed 3 armor at Target 92 / Speed 20.
            a.level_box.set('85')
            a.rarity_box.set('Heroic')
            a.enhance_box.set('+0')
            a.slot_box.set('Armor')
            a.set_box.set('Speed')
            a.main_box.set('Defense')
            for i, (st, val) in enumerate([('Defense %', '6'), ('Health %', '7'), ('Speed', '3')]):
                a.rows[i]['box'].set(st)
                a.rows[i]['var'].set(val)
            a.target_var.set('92')
            a.speed_target_var.set('20')
            a.recalc()
            self.assertEqual(a.advice.cget('text'), 'Speed chase (+3)')
            self.assertEqual(str(a.advice.cget('style')), 'Card.accent.Pill.TLabel')
            # Turn OFF Speed chase: controls disable, advice reverts to score, persists to settings.json.
            a.speed_chase_var.set(False)
            a.toggle_speed_chase()
            self.assertFalse(a.cfg['speed_chase'])
            self.assertIn('disabled', a.speed_target_entry.state())
            self.assertIn('disabled', a.bulk_speed_entry.state())
            self.assertNotIn('speed_chase', a.view)
            self.assertEqual(a.advice.cget('text'), 'Stop here')
            with open(path, encoding='utf-8') as f:
                self.assertFalse(json.load(f)['speed_chase'])
            # Turn back ON.
            a.speed_chase_var.set(True)
            a.toggle_speed_chase()
            self.assertTrue(a.cfg['speed_chase'])
            self.assertNotIn('disabled', a.speed_target_entry.state())
            self.assertEqual(a.advice.cget('text'), 'Speed chase (+3)')
        finally:
            if a.calc_job:
                a.root.after_cancel(a.calc_job)
            a.root.destroy()
            os.unlink(path)

    def test_non_supported_levels_rejected(self):
        self.assertEqual(app.clean_item({'level': 70, 'rarity': 'Epic', 'enhance': 0})['level'], 85)
        self.assertEqual(app.clean_item({'level': 88, 'rarity': 'Epic', 'enhance': 0})['level'], 88)
        self.assertEqual(app.clean_item({'level': 90, 'rarity': 'Epic', 'enhance': 15})['level'], 90)
        r70 = inventory.Reading(70, 'Rare', 0, 'necklace', 'Speed', 'hp', 472, [('spd', 2), ('res', 6)], 14, None, False, False)
        self.assertFalse(r70.valid())
        e70 = bulk.EnhanceReading(70, 'Rare', 0, 'necklace', 'Speed', 'hp', 472, [('spd', 2), ('res', 6)], [1, 1], [0, 0], 14, None, False, False)
        self.assertFalse(e70.valid())
        e90 = bulk.EnhanceReading(90, 'Epic', 15, 'weapon', 'Speed', 'atk', 525, [('spd', 10), ('cc', 10), ('cd', 10), ('atk_pct', 10)], [2, 2, 2, 2], [0, 0, 0, 0], 70, None, False, False)
        self.assertFalse(e90.valid())

    def test_missing_spec_hints_and_null_target_and_clear_lv90(self):
        self.assertEqual(app.evaluate(item(rarity='Normal', enhance=3, main=None, subs=[]), 85)['hint'],
                         ('hint_fill_one', {'n': 1}))
        self.assertEqual(app.evaluate(item(rarity='Normal', enhance=3, main=None, subs=[('spd', 4)]), 85)['hint'],
                         ('hint_fill_main', {'n': 1}))
        self.assertEqual(app.evaluate(item(rarity='Normal', enhance=3, main='atk', subs=[]), 85)['hint'],
                         ('hint_fill_subs_one', {'n': 1}))
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump({'target_score': None}, f)
            cfg_path = f.name
        try:
            self.assertIsNone(app.load_settings(cfg_path)['target_score'])
        finally:
            os.unlink(cfg_path)
        a = app.App(tk.Tk(), settings=tempfile.NamedTemporaryFile(suffix='.json', delete=False).name)
        try:
            a.root.withdraw()
            a.show_item(item(level=90, rarity='Epic', enhance=15, main='atk',
                             subs=[('spd', 10), ('cc', 10), ('cd', 10), ('atk_pct', 10)]))
            a.clear()
            self.assertEqual(a.level_box.get(), '90')
            self.assertEqual(a.enhance_box.get(), '+15')
            self.assertIn('disabled', a.enhance_box.state())
        finally:
            settings_path = a.settings_path
            if a.calc_job:
                a.root.after_cancel(a.calc_job)
            a.root.destroy()
            os.unlink(settings_path)

    def test_log_error_rotates(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_path = os.path.join(tmp, 'app_error.log')
            prev_path = os.path.join(tmp, 'app_error.prev.log')
            with open(log_path, 'w', encoding='utf-8') as f:
                f.write('x' * app.ERROR_LOG_MAX_BYTES)
            with mock.patch.object(app, 'LOGS', tmp):
                app.log_error('rotated entry')
            self.assertTrue(os.path.isfile(prev_path))
            self.assertEqual(os.path.getsize(prev_path), app.ERROR_LOG_MAX_BYTES)
            with open(log_path, encoding='utf-8') as f:
                self.assertIn('rotated entry', f.read())

    def test_bulk_ux_ranking_summary_and_filtered_level(self):
        a = app.App(tk.Tk(), settings=tempfile.NamedTemporaryFile(suffix='.json', delete=False).name)
        try:
            a.root.withdraw()
            self.assertFalse(hasattr(a, 'bulk_other_chk'))
            s_keep = [('spd', 4), ('cc', 5), ('cd', 7), ('atk', 40)]
            c_keep = bulk.BulkCell(0, 85, 'Epic', 0, 'atk_pct', score.main_shown('atk_pct', 85, 0), s_keep,
                                   [1, 1, 1, 1], [0, 0, 0, 0], score.game_score('atk_pct', s_keep, 85, 0),
                                   gear_set='Speed', sub4_locked=False)
            s_spd = [('spd', 8), ('eff', 4), ('hp', 155)]
            c_spd = bulk.BulkCell(1, 85, 'Heroic', 3, 'hp_pct', score.main_shown('hp_pct', 85, 3), s_spd,
                                  [2, 1, 1], [4, 0, 0], score.game_score('hp_pct', s_spd, 85, 3),
                                  gear_set='Speed', sub4_locked=True)
            s_stop = [('atk', 66), ('def', 28), ('eff', 4), ('res', 4)]
            c_stop = bulk.BulkCell(2, 85, 'Epic', 3, 'hp', score.main_shown('hp', 85, 3), s_stop,
                                   [2, 1, 1, 1], [33, 0, 0, 0], score.game_score('hp', s_stop, 85, 3),
                                   gear_set='Hit', sub4_locked=False)
            c70 = bulk.BulkCell(6, 70, 'Rare', 0, 'def', 52, [('hp', 138), ('res', 4)],
                                [1, 1], [0, 0], 11, gear_set='Speed', sub4_locked=True)
            cells = [None] * bulk.GRID_SLOTS
            cells[0], cells[1], cells[2], cells[6] = c_keep, c_spd, c_stop, c70
            grid = bulk.BulkGrid(tuple(cells))
            self.assertTrue(grid.valid())
            a.apply_read(grid, mock.Mock(), platform='emulator')
            self.assertEqual(a.bulk_selected, 0)
            self.assertTrue(a.bulk_tiles[0]['bot'].cget('text').startswith('★ '))
            self.assertEqual(a.bulk_tiles[6]['bot'].cget('text'), i18n.t('bulk_filtered'))
            counts = app.bulk_summary_counts(a.bulk_views)
            self.assertEqual(counts['keep'], 1)
            self.assertEqual(counts['speed'], 1)
            self.assertEqual(counts['stop'], 1)
            self.assertEqual(counts['eligible'], 3)
            self.assertIn(f"Keep {counts['keep']}", a.bulk_summary_lbl.cget('text'))
            a.select_bulk_cell(6)
            self.assertIn('disabled', a.open_single_btn.state())
            a.open_selected_in_single()
            self.assertEqual(a.cfg['mode'], 'bulk')
            a.select_best_bulk_cell()
            self.assertEqual(a.bulk_selected, 0)
            self.assertNotIn('disabled', a.open_single_btn.state())
            a.open_selected_in_single()
            self.assertEqual(a.cfg['mode'], 'single')
            self.assertEqual(a.level_box.get(), '85')
        finally:
            settings_path = a.settings_path
            if a.calc_job:
                a.root.after_cancel(a.calc_job)
            a.root.destroy()
            os.unlink(settings_path)

    def _private_bulk_files(self, name):
        import re
        cal = Path(app.HERE) / 'calib' / 'epic_seven_1.0.1057'
        pat = re.compile(rf'^{name}_\d+x\d+\.png$')
        return sorted(p for p in cal.glob(f'{name}_*.png') if pat.match(p.name)) if cal.is_dir() else []

    def test_bulk_private_images(self):
        import build_assets
        fx = json.loads((Path(app.HERE) / 'tests' / 'fixtures' / 'bulk.json').read_text(encoding='utf-8'))
        reader = bulk.BulkReader()
        self.assertTrue(reader.ready)
        checked = 0
        for name in ('bulk', 'bulk_2'):
            for path in self._private_bulk_files(name):
                checked += 1
                with self.subTest(path=path.name):
                    res = reader.read(build_assets.load(path))
                    if '960x540' in path.name:
                        self.assertIsNone(res)
                        continue
                    self.assertIsNotNone(res)
                    self.assertTrue(res.valid())
                    for idx, (cell, truth) in enumerate(zip(res.cells, fx[name])):
                        if cell is None:
                            if truth is not None:
                                for full_size in ('1620x1080', '1728x1080', '1800x1080', '1920x1080', '2160x1080',
                                                  '2340x1080', '2400x1080', '2520x1080'):
                                    self.assertNotIn(full_size, path.name, (path.name, idx))
                            continue
                        got = list(cell[:10]) + [cell.slot, cell.gear_set, cell.mod, cell.sub4_locked]
                        self.assertEqual(got, truth, (path.name, idx))
        if not checked:
            self.skipTest('Private bulk captures missing')
        for tool, screen in [
            ('idle-forge', 'main'), ('idle-forge', 'storage'),
            ('secret-shop', 'shop_bottom'), ('secret-shop', 'shop_top'),
            ('auto-repeat-battle', 'battle'), ('auto-repeat-battle', 'stage_info'), ('auto-repeat-battle', 'lobby'),
            ('draft-helper', 'draft'), ('draft-helper', 'pick'),
            ('auto-labyrinth', 'map'), ('auto-labyrinth', 'battle'), ('auto-labyrinth', 'lobby'),
        ]:
            path = build_assets.ROOT.parent / tool / 'calib/epic_seven_1.0.1057' / (screen + '_1280x720.png')
            if path.exists():
                self.assertIsNone(reader.read(build_assets.load(path)), str(path))

    def test_enhance_private_images(self):
        import build_assets
        fx = json.loads((Path(app.HERE) / 'tests' / 'fixtures' / 'bulk.json').read_text(encoding='utf-8'))
        reader = bulk.EnhanceReader()
        self.assertTrue(reader.ready)
        checked = 0
        for name in ('enhance', 'enhance_2', 'enhance_rare', 'enhance_heroic', 'enhance_max', 'enhance_helmet',
                     'modify_weapon',
                     'modify_weapon_85', 'modify_weapon_85_2', 'modify_weapon_90', 'modify_armor', 'modify_helmet',
                     'modify_ring_mod'):
            for path in self._private_bulk_files(name):
                checked += 1
                with self.subTest(path=path.name):
                    res = reader.read(build_assets.load(path))
                    self.assertIsNotNone(res)
                    self.assertTrue(res.valid())
                    self.assertEqual(list(res), fx[name])
        for fname, key in (('enhance_steam_88_1374x773.png', 'enhance_steam_88'),
                           ('enhance_steam_88_p6_1374x773.png', 'enhance_steam_88_p6'),
                           ('enhance_steam_88_reopen_1625x914.png', 'enhance_steam_88_reopen')):
            steam_path = Path(app.HERE) / 'calib' / 'epic_seven_1.0.1057' / fname
            if steam_path.is_file():
                checked += 1
                with self.subTest(path=steam_path.name):
                    res = reader.read(build_assets.load(steam_path))
                    self.assertIsNotNone(res)
                    self.assertTrue(res.valid())
                    self.assertEqual(list(res), fx[key])
        if not checked:
            self.skipTest('Private enhance captures missing')
        for tool, screen in [
            ('idle-forge', 'main'), ('idle-forge', 'storage'),
            ('secret-shop', 'shop_bottom'), ('secret-shop', 'shop_top'),
            ('auto-repeat-battle', 'battle'), ('auto-repeat-battle', 'stage_info'), ('auto-repeat-battle', 'lobby'),
            ('draft-helper', 'draft'), ('draft-helper', 'pick'),
            ('auto-labyrinth', 'map'), ('auto-labyrinth', 'battle'), ('auto-labyrinth', 'lobby'),
        ]:
            path = build_assets.ROOT.parent / tool / 'calib/epic_seven_1.0.1057' / (screen + '_1280x720.png')
            if path.exists():
                self.assertIsNone(reader.read(build_assets.load(path)), str(path))

    def test_inventory_rejects_bulk_and_enhance(self):
        import build_assets
        reader = inventory.Reader()
        checked = 0
        for name in ('bulk', 'bulk_2', 'enhance', 'enhance_2', 'enhance_rare', 'enhance_heroic'):
            for path in self._private_bulk_files(name):
                checked += 1
                with self.subTest(path=path.name):
                    self.assertIsNone(reader.read(build_assets.load(path)))
        for fname in ('enhance_steam_88_1374x773.png', 'enhance_steam_88_p6_1374x773.png'):
            steam_path = Path(app.HERE) / 'calib' / 'epic_seven_1.0.1057' / fname
            if steam_path.is_file():
                checked += 1
                with self.subTest(path=steam_path.name):
                    self.assertIsNone(reader.read(build_assets.load(steam_path)))
        if not checked:
            self.skipTest('Private bulk/enhance captures missing')


class Interface(unittest.TestCase):
    def test_auto_read_frame_diff_backoff_and_no_flash(self):
        # Frame-diff helper: identical frames match; real +3 -> +6 pair differs.
        blank = np.zeros((540, 960, 3), np.uint8)
        t0 = inventory.frame_thumb(blank)
        self.assertTrue(inventory.frames_same(t0, inventory.frame_thumb(blank.copy())))
        cal = Path(app.HERE) / 'calib' / 'epic_seven_1.0.1057'
        p1, p2 = cal / 'enhance_steam_88_1374x773.png', cal / 'enhance_steam_88_p6_1374x773.png'
        if p1.is_file() and p2.is_file():
            import build_assets
            self.assertFalse(inventory.frames_same(inventory.frame_thumb(build_assets.load(p1)),
                                                   inventory.frame_thumb(build_assets.load(p2))))

        # capture_pair with prev_thumb skips the second capture on an unchanged frame.
        fake_win = mock.Mock()
        fake_win.find.return_value = True
        fake_win.count = 1
        fake_win.minimized.return_value = False
        fake_win.client_size.return_value = (1280, 720)
        fake_win.capture.return_value = blank
        state = [None]
        with mock.patch.object(inventory.time, 'sleep') as sleep_mock:
            first_pair = inventory.capture_pair(fake_win, prev_thumb=state)
            self.assertIsInstance(first_pair, tuple)
            self.assertEqual(fake_win.capture.call_count, 2)
            self.assertEqual(sleep_mock.call_count, 1)
            second = inventory.capture_pair(fake_win, prev_thumb=state)
            self.assertEqual(second, inventory.UNCHANGED)
            self.assertEqual(fake_win.capture.call_count, 3)
            self.assertEqual(sleep_mock.call_count, 1)

        # Auto-read keeps read_btn steadily disabled (no flashing) and backs off 800 -> 1600 ms.
        a = self.a
        a.auto.set(True)
        delays = []
        orig_after = a.root.after

        def spy_after(ms, func=None, *args):
            if func == a.start_read:
                delays.append(ms)
                return 'spy'
            return orig_after(ms, func, *args)

        def pump_read(want):
            end = time.time() + 2
            while len(delays) < want and time.time() < end:
                a.root.update()
                time.sleep(0.01)
            a.root.update()

        with mock.patch.object(a.root, 'after', side_effect=spy_after), \
                mock.patch.object(a.root, 'after_cancel'), \
                mock.patch.object(a, 'capture_item', return_value=inventory.UNCHANGED):
            for idx in range(1, 5):
                a.start_read()
                pump_read(idx)
                self.assertIn('disabled', a.read_btn.state())
                self.assertIn('disabled', a.bulk_read_btn.state())
        self.assertEqual(delays, [800, 800, 1600, 1600])
        a.stop_read()
        self.assertNotIn('disabled', a.read_btn.state())
        self.assertNotIn('disabled', a.bulk_read_btn.state())

    def test_steam_read_preserves_manual_input_on_failure(self):
        a = self.a
        self.assertFalse(a.auto.get())
        record = mock.Mock()
        gear = inventory.Reading(85, 'Heroic', 4, 'helmet', 'Critical', 'hp', 972,
                                 [['def', 28], ['spd', 6], ['hp_pct', 8]], 32, None, False, False)
        a.apply_read(gear, record)
        self.assertEqual(a.read_item()['enhance'], 3)
        record.assert_called_once_with('steam')
        before = a.read_item()
        a.auto.set(True)
        a.apply_read(gear, record)
        a.apply_read('read_failed', record)
        self.assertEqual(a.read_item(), before)
        record.assert_called_once_with('steam')
        a.set_language('vi')
        self.assertEqual(a.read_note.cget('text'), i18n.t('read_failed'))
        a.apply_read(gear._replace(gear_set=None), record)
        self.assertEqual(a.set_box.get(), app.NO_DATA)
        self.assertIsNone(a.read_item()['set'])
        self.assertEqual(record.call_count, 2)

    def test_source_and_mode_switch_and_bulk_flow(self):
        a = self.a
        self.assertEqual((a.cfg['source'], a.cfg['mode']), ('steam', 'single'))
        a.source_var.set('emulator')
        a.change_source()
        self.assertEqual(a.cfg['source'], 'emulator')
        self.assertEqual(a.read_note.cget('text'), i18n.t('read_ready_emu'))
        a.apply_read('read_emu_adb_off', mock.Mock(), platform='emulator')
        self.assertEqual(a.read_note.cget('text'), i18n.t('read_emu_adb_off'))

        record = mock.Mock()
        s1 = [('spd', 6), ('hp_pct', 8), ('def', 28)]
        c1 = bulk.BulkCell(0, 85, 'Heroic', 4, 'hp', score.main_shown('hp', 85, 4), s1,
                           [2, 1, 1], [3, 0, 0], score.game_score('hp', s1, 85, 4), sub4_locked=True)
        s2 = [('atk_pct', 16), ('cd', 27), ('cc', 5), ('hp_pct', 16)]
        c2 = bulk.BulkCell(5, 88, 'Epic', 15, 'spd', score.main_shown('spd', 88, 15), s2,
                           [2, 4, 1, 2], [0, 0, 0, 0], score.game_score('spd', s2, 88, 15), sub4_locked=False)
        grid = bulk.BulkGrid((c1, None, None, None, None, c2) + (None,) * 10)
        self.assertTrue(grid.valid())

        # Reading a Bulk grid while in Single mode auto-switches to Bulk mode, selects best slot, and records emulator usage.
        a.apply_read(grid, record, platform='emulator')
        self.assertEqual(a.cfg['mode'], 'bulk')
        self.assertEqual(a.bulk_selected, 5)
        record.assert_called_once_with('emulator')
        self.assertIn('Slot #6', a.bulk_head_lbl.cget('text'))

        # Filtering out level 85 marks slot 1 as Filtered.
        a.bulk_level_vars[85].set(False)
        a.on_bulk_levels_changed()
        self.assertEqual(a.bulk_tiles[0]['bot'].cget('text'), i18n.t('bulk_filtered'))
        self.assertEqual(a.bulk_tiles[5]['top'].cget('text'), 'Lv88 +15 · Epic')
        a.select_bulk_cell(5)
        self.assertIn('Slot #6', a.bulk_head_lbl.cget('text'))

        # Open in Single transfers the selected item and exact rolls, and keeps them across target edits.
        a.open_selected_in_single()
        self.assertEqual(a.cfg['mode'], 'single')
        self.assertEqual(a.exact_rolls, [2, 4, 1, 2])
        self.assertEqual(a.real_enhance, 15)
        a.target_var.set('92')
        self.wait_calc()
        self.assertEqual(a.exact_rolls, [2, 4, 1, 2])
        self.assertTrue(a.view['exact_rolls'])

        # Reading an Inventory item while in Bulk mode auto-switches back to Single mode.
        a.mode_var.set('bulk')
        a.change_mode()
        gear = inventory.Reading(85, 'Heroic', 4, 'helmet', 'Critical', 'hp', 972,
                                 [['def', 28], ['spd', 6], ['hp_pct', 8]], 32, None, False, False)
        a.apply_read(gear, record, platform='emulator')
        self.assertEqual(a.cfg['mode'], 'single')
        self.assertEqual(record.call_count, 2)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, 'settings.json')
        app.save_settings(dict(app.DEFAULTS, theme='light', language='en'), self.path)
        i18n.set_language('en')
        self.root = tk.Tk()
        self.root.withdraw()
        self.a = app.App(self.root, settings=self.path)

    def tearDown(self):
        try:
            if self.a.calc_job:
                self.a.root.after_cancel(self.a.calc_job)
        except tk.TclError:
            pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        self.tmp.cleanup()

    def type_item(self, level='85', rarity='Epic', enhance='+3', main='Health', subs=()):
        a = self.a
        a.level_box.set(level)
        a.rarity_box.set(rarity)
        a.enhance_box.set(enhance)
        a.main_box.set(main)
        for row, (stat, value) in zip(a.rows, subs):
            row['box'].set(stat)
            row['var'].set(value)
        a.changed()

    def wait_calc(self):
        end = time.time() + 2
        while self.a.calc_job and time.time() < end:
            self.root.update()
            time.sleep(0.01)
        self.assertIsNone(self.a.calc_job)

    def test_type_an_item(self):
        a = self.a
        self.assertEqual(a.pill.cget('text'), '● Type an item')
        self.assertEqual((a.score_label.cget('text'), str(a.score_label.cget('style'))), ('—', 'ScoreTileMuted.TLabel'))
        self.assertFalse(a.more_section.opened)
        self.type_item(subs=[('Speed', '4'), ('Critical Hit Chance', '5'), ('Critical Hit Damage', '6'), ('Attack %', '8')])
        self.assertEqual(a.score_label.cget('text'), '—')
        self.wait_calc()
        self.assertEqual(a.score_label.cget('text'), '38')
        self.assertEqual(a.pill.cget('text'), '● Score 38')
        self.assertIn('Fribbels: 31', a.fribbels_label.cget('text'))
        self.assertEqual(a.main_value.cget('text'), '864')
        self.assertEqual(sorted(r['rolls'].cget('text') for r in a.rows), ['×1', '×1', '×1', '×2'])
        self.assertEqual([r['unit'].cget('text') for r in a.rows], ['', '%', '%', '%'])
        self.assertEqual(a.proj_cap.cget('text'), 'At +15 (Reforged)')
        self.assertRegex(a.proj_sub.cget('text'), r'^Range \d+–\d+$')
        self.assertEqual(a.verdict_cap.cget('text'), 'Hit 85')
        self.assertIn(a.advice.cget('text'), ('Keep enhancing', 'Borderline', 'Stop here'))
        # Toggle collapsible More details section open and closed.
        a.more_section.toggle()
        self.assertTrue(a.more_section.opened)
        self.assertTrue(a.more_section.body.winfo_manager())
        self.assertTrue(a.mod_preview_frame.winfo_manager())
        a.more_section.toggle()
        self.assertFalse(a.more_section.opened)
        self.assertFalse(a.more_section.body.winfo_manager())
        a.speed_chase_var.set(False)
        a.toggle_speed_chase()
        a.target_var.set('200')
        self.wait_calc()
        self.assertEqual(a.verdict_val.cget('text'), '0%')
        self.assertEqual((a.advice.cget('text'), str(a.advice.cget('style'))), ('Stop here', 'Card.bad.Pill.TLabel'))
        a.target_var.set('')
        self.wait_calc()
        self.assertEqual(a.verdict_sub.cget('text'), 'Set a target')
        self.assertFalse(a.advice.winfo_manager())

    def test_main_value_is_computed(self):
        a = self.a
        self.assertEqual(str(a.main_value.cget('style')), 'ReadonlyField.TLabel')
        self.assertIn('disabled', a.main_value.state())
        self.assertEqual(a.main_value.cget('text'), '')
        self.type_item(level='88', enhance='+15', main='Attack %')
        self.wait_calc()
        self.assertEqual(a.main_value.cget('text'), '65%')
        self.type_item(level='85', enhance='+6', main='Speed')
        self.wait_calc()
        self.assertEqual(a.main_value.cget('text'), '17')
        a.main_box.set('')
        a.changed()
        self.wait_calc()
        self.assertEqual(a.main_value.cget('text'), '')

    def test_shown_percent_matches_advice(self):
        a = self.a
        a.speed_chase_var.set(False)
        a.toggle_speed_chase()
        sims = np.array([50.0] * 804 + [80.0] * 196)
        with mock.patch.object(score, 'simulate', return_value=sims):
            self.type_item(enhance='+0', subs=[('Speed', '3'), ('Critical Hit Chance', '4'), ('Critical Hit Damage', '5'),
                                               ('Effectiveness', '6')])
            a.target_var.set('70')
            self.wait_calc()
        self.assertEqual(a.verdict_cap.cget('text'), 'Hit 70')
        self.assertEqual(a.verdict_val.cget('text'), '20%')
        self.assertEqual((a.advice.cget('text'), str(a.advice.cget('style'))), ('Borderline', 'Card.warn.Pill.TLabel'))
        self.assertIn('5,000 simulations', a.plan_note.cget('text'))

    def test_at_15_and_level_90(self):
        a = self.a
        self.type_item(enhance='+15', subs=[('Speed', '18'), ('Critical Hit Chance', '4'), ('Attack %', '7'),
                                            ('Critical Hit Damage', '6')])
        self.wait_calc()
        self.assertEqual(a.score_label.cget('text'), '81')
        self.assertEqual(a.score_sub.cget('text'), 'Reforged: 94')
        self.assertEqual(a.main_value.cget('text'), '2,700')
        self.assertEqual(a.rows[0]['rolls'].cget('text'), '×6')
        self.assertEqual(a.proj_cap.cget('text'), 'Final score')
        self.assertEqual(a.proj_val.cget('text'), '94')
        self.assertEqual(a.proj_sub.cget('text'), 'Target 85')
        self.assertEqual(a.advice.cget('text'), 'Good')
        self.assertEqual((str(a.advice.cget('style')), str(a.pill.cget('style'))), ('Card.fg.Pill.TLabel', 'fg.Pill.TLabel'))
        self.assertEqual(a.style.lookup('Card.fg.Pill.TLabel', 'foreground'), app.PALETTES['light']['fg'])
        self.assertEqual(a.style.layout('fg.Pill.TLabel'), a.style.layout('muted.Pill.TLabel'))
        a.target_var.set('55')
        self.wait_calc()
        self.assertEqual(a.advice.cget('text'), 'Great')
        self.assertEqual(str(a.advice.cget('style')), 'Card.ok.Pill.TLabel')
        a.level_box.set('90')
        a.changed()
        self.assertEqual(a.enhance_box.get(), '+15')
        self.assertTrue(a.enhance_box.instate(['disabled']))
        self.wait_calc()
        self.assertNotIn('Reforged', a.score_sub.cget('text'))
        self.assertEqual(a.main_value.cget('text'), '2,835')
        self.assertEqual(a.hint.cget('text'), 'Level 90 items are reforged and already at +15.')
        a.rows[0]['var'].set('40')
        self.wait_calc()
        self.assertEqual(a.hint.cget('text'), 'Speed 40 does not fit a level 90 Epic item at +15; check it.')
        self.assertEqual(str(a.hint.cget('style')), 'CardWarn.TLabel')
        self.assertEqual(str(a.pill.cget('style')), 'warn.Pill.TLabel')
        self.assertEqual(str(a.rows[0]['entry'].cget('style')), 'Bad.TEntry')
        self.assertFalse(a.advice.winfo_manager())
        a.level_box.set('88')
        a.changed()
        self.assertFalse(a.enhance_box.instate(['disabled']))

    def test_impossible_values_in_the_window(self):
        a = self.a
        self.type_item(enhance='+15', subs=[('Speed', '4'), ('Critical Hit Chance', '4'), ('Critical Hit Damage', '5'),
                                            ('Effectiveness', '5')])
        a.target_var.set('20')
        self.wait_calc()
        self.assertEqual(a.hint.cget('text'),
                         'These values do not fit a level 85 Epic item at +15; check the enhancement and the values.')
        self.assertEqual(str(a.enhance_box.cget('style')), 'Bad.SegTrack.TFrame')
        self.assertEqual(a.score_label.cget('text'), '50')
        for widget in (a.advice, a.plan_note):
            self.assertFalse(widget.winfo_manager(), widget)
        self.assertEqual((a.check.cget('text'), str(a.check.cget('style'))), ('Check the values first.', 'CardWarn.TLabel'))
        self.assertTrue(a.check.winfo_manager())
        self.assertEqual([r['rolls'].cget('text') for r in a.rows], [''] * 4)
        self.assertEqual(str(a.pill.cget('style')), 'warn.Pill.TLabel')
        a.enhance_box.set('+0')
        a.changed()
        self.wait_calc()
        self.assertEqual(str(a.enhance_box.cget('style')), 'SegTrack.TFrame')
        self.assertFalse(a.check.winfo_manager())
        self.assertTrue(a.advice.winfo_manager())
        a.rows[0]['var'].set('40')
        self.wait_calc()
        self.assertEqual(a.hint.cget('text'), 'Speed 40 does not fit a level 85 Epic item at +0; check it.')
        self.assertEqual([str(r['entry'].cget('style')) for r in a.rows], ['Bad.TEntry', 'TEntry', 'TEntry', 'TEntry'])
        self.assertEqual(str(a.enhance_box.cget('style')), 'SegTrack.TFrame')
        self.assertFalse(a.advice.winfo_manager())
        a.set_language('vi')
        self.assertEqual(a.hint.cget('text'), 'Speed 40 không khớp với trang bị Epic cấp 85 ở +0; hãy kiểm tra lại.')
        self.assertEqual(a.check.cget('text'), 'Kiểm tra lại các chỉ số trước.')
        a.set_language('en')

    def test_finished_item_after_clear(self):
        a = self.a
        finished = [('Speed', '18'), ('Critical Hit Chance', '4'), ('Attack %', '7'), ('Critical Hit Damage', '6')]
        self.type_item(enhance='+15', subs=finished)
        self.wait_calc()
        self.assertEqual((a.view['state'], a.view['odd']), ('ok', False))
        a.clear()
        self.assertEqual(a.enhance_box.get(), '+0')
        self.type_item(enhance=a.enhance_box.get(), subs=finished)
        self.wait_calc()
        self.assertEqual(a.hint.cget('text'),
                         'These values do not fit a level 85 Epic item at +0; check the enhancement and the values.')
        self.assertEqual(str(a.enhance_box.cget('style')), 'Bad.SegTrack.TFrame')
        self.assertEqual([str(r['entry'].cget('style')) for r in a.rows], ['TEntry'] * 4)
        self.assertEqual(str(a.pill.cget('style')), 'warn.Pill.TLabel')
        self.assertFalse(a.advice.winfo_manager())
        a.set_language('vi')
        self.assertEqual(a.hint.cget('text'), 'Các giá trị này không khớp với trang bị Epic cấp 85 ở +0; hãy kiểm tra lại '
                                              'mức cường hoá và các giá trị.')
        a.set_language('en')
        a.enhance_box.set('+15')
        a.changed()
        self.wait_calc()
        self.assertEqual(str(a.enhance_box.cget('style')), 'SegTrack.TFrame')
        self.assertEqual((a.view['odd'], a.score_sub.cget('text')), (False, 'Reforged: 94'))
        self.assertTrue(a.advice.winfo_manager())

    def test_values_that_fit_no_enhancement_in_the_window(self):
        a = self.a
        self.type_item(enhance='+15', main='Attack %', subs=[('Speed', '16'), ('Critical Hit Chance', '14'),
                                                             ('Critical Hit Damage', '22'), ('Health %', '13')])
        self.wait_calc()
        self.assertEqual(a.hint.cget('text'), 'These values do not fit a level 85 Epic item; check them.')
        self.assertEqual(str(a.hint.cget('style')), 'CardWarn.TLabel')
        self.assertEqual(str(a.enhance_box.cget('style')), 'SegTrack.TFrame')
        self.assertEqual([str(r['entry'].cget('style')) for r in a.rows], ['Bad.TEntry'] * 4)
        self.assertEqual(a.check.cget('text'), 'Check the values first.')
        self.assertFalse(a.advice.winfo_manager())
        a.set_language('vi')
        self.assertEqual(a.hint.cget('text'), 'Các giá trị này không khớp với trang bị Epic cấp 85; hãy kiểm tra lại.')
        a.set_language('en')
        a.rows[1]['var'].set('4')
        a.rows[2]['var'].set('6')
        self.wait_calc()
        self.assertEqual((a.view['state'], a.view['odd']), ('ok', False))
        self.assertEqual([str(r['entry'].cget('style')) for r in a.rows], ['TEntry'] * 4)
        self.assertEqual(str(a.enhance_box.cget('style')), 'SegTrack.TFrame')

    def test_big_numbers_in_game_style(self):
        a = self.a
        self.type_item(enhance='+15', subs=[('Speed', '1500'), ('Critical Hit Chance', '4'), ('Attack %', '7'),
                                            ('Critical Hit Damage', '6')])
        self.wait_calc()
        self.assertEqual(a.hint.cget('text'), 'Speed 1,500 does not fit a level 85 Epic item at +15; check it.')
        self.assertEqual((a.score_label.cget('text'), a.pill.cget('text')), ('3,045', '● Score 3,045'))
        a.set_language('vi')
        self.assertEqual((a.score_label.cget('text'), a.pill.cget('text')), ('3,045', '● Điểm 3,045'))
        a.set_language('en')
        a.rows[0]['var'].set('18')
        a.target_var.set('999')
        self.wait_calc()
        self.assertEqual(a.proj_val.cget('text'), '94')
        self.assertEqual(a.proj_sub.cget('text'), 'Target 999')
        self.assertEqual(a.plan_note.cget('text'), 'Good ≥ 999 · Great ≥ 1,009')
        a.set_language('vi')
        self.assertEqual(a.plan_note.cget('text'), 'Tốt ≥ 999 · Rất tốt ≥ 1,009')
        a.set_language('en')
        with mock.patch.object(score, 'final_score', return_value=1234):
            a.target_var.set('998')
            self.wait_calc()
        self.assertEqual(a.score_sub.cget('text'), 'Reforged: 1,234')
        self.assertEqual(a.proj_val.cget('text'), '1,234')
        with mock.patch.object(score, 'simulate', return_value=np.full(1000, 2345.0)):
            a.enhance_box.set('+12')
            a.changed()
            self.wait_calc()
        self.assertEqual(a.proj_val.cget('text'), '2,345')
        self.assertEqual(a.proj_sub.cget('text'), 'Range 2,345–2,345')
        self.assertEqual(a.verdict_val.cget('text'), '100%')

    def test_empty_score_card_keeps_score_line(self):
        a = self.a
        self.assertEqual(a.score_label.winfo_manager(), 'pack')
        self.assertEqual((a.score_label.cget('text'), str(a.score_label.cget('style'))), ('—', 'ScoreTileMuted.TLabel'))
        self.assertEqual(a.style.lookup('ScoreTileMuted.TLabel', 'foreground'), app.PALETTES['light']['muted'])
        self.assertEqual(a.style.lookup('ScoreTileMuted.TLabel', 'font'), a.style.lookup('ScoreTile.TLabel', 'font'))
        self.assertEqual(a.empty.winfo_manager(), 'pack')
        self.type_item(subs=[('Speed', '4'), ('Critical Hit Chance', '5'), ('Critical Hit Damage', '6'), ('Attack %', '8')])
        self.wait_calc()
        self.assertEqual(str(a.score_label.cget('style')), 'ScoreTile.TLabel')
        self.assertEqual(a.empty.winfo_manager(), '')
        a.clear()
        self.assertEqual((a.score_label.cget('text'), str(a.score_label.cget('style'))), ('—', 'ScoreTileMuted.TLabel'))
        a.set_language('vi')
        self.assertEqual(a.score_cap.cget('text'), 'Điểm trang bị')

    def test_unset_boxes_are_muted(self):
        a, c = self.a, app.PALETTES['light']
        self.assertEqual(app.NO_DATA, '—')
        self.assertEqual(list(a.rows[0]['box'].cget('values'))[0], '—')
        self.assertEqual([r['box'].get() for r in a.rows], ['—'] * 4)
        self.assertEqual([str(b.cget('style')) for b in [a.main_box] + [r['box'] for r in a.rows]],
                         ['Unset.Card.TCombobox'] * 5)
        self.assertEqual(a.style.lookup('Unset.Card.TCombobox', 'foreground', ['readonly']), c['muted'])
        self.assertEqual(a.style.lookup('Unset.Card.TCombobox', 'foreground', ['disabled']), c['disabled'])
        self.assertEqual(a.style.lookup('Card.TCombobox', 'foreground', ['readonly']), c['fg'])
        self.assertEqual([s['stat'] for s in a.read_item()['subs']], [None] * 4)
        self.type_item(subs=[('Speed', '4'), ('Critical Hit Chance', '5')])
        self.wait_calc()
        self.assertEqual([str(b.cget('style')) for b in [a.main_box] + [r['box'] for r in a.rows]],
                         ['Card.TCombobox'] * 3 + ['Unset.Card.TCombobox'] * 2)
        a.rows[2]['box'].set('Health')
        a.changed()
        self.wait_calc()
        self.assertEqual(str(a.rows[2]['box'].cget('style')), 'Bad.Card.TCombobox')
        a.rows[2]['box'].set(app.NO_DATA)
        a.changed()
        self.wait_calc()
        self.assertIsNone(a.read_item()['subs'][2]['stat'])
        self.assertEqual(str(a.rows[2]['box'].cget('style')), 'Unset.Card.TCombobox')
        a.toggle_theme()
        self.assertEqual(a.style.lookup('Unset.Card.TCombobox', 'foreground', ['readonly']), app.PALETTES['dark']['muted'])
        a.clear()
        self.assertEqual([str(b.cget('style')) for b in [a.main_box] + [r['box'] for r in a.rows]],
                         ['Unset.Card.TCombobox'] * 5)

    def test_clear_button_tip(self):
        a = self.a
        self.assertEqual(a.clear_btn.cget('text'), '')
        self.assertTrue(bool(a.clear_btn.cget('image')))
        self.assertIsInstance(a.clear_tip, app.Tip)
        self.assertIs(a.clear_tip.widget, a.clear_btn)
        self.assertIsInstance(a.bulk_clear_tip, app.Tip)
        self.assertEqual(a.clear_tip.text, 'Clear the main stat, substats and enhancement (level 90 stays +15). Level and rarity stay.')
        a.set_language('vi')
        self.assertEqual(a.clear_tip.text, 'Xoá chỉ số chính, chỉ số phụ và mức cường hoá (cấp 90 giữ +15). Cấp và độ hiếm giữ nguyên.')
        self.assertEqual(a.bulk_clear_tip.text, i18n.STRINGS['tip_bulk_clear']['vi'])
        a.set_language('en')
        self.assertEqual(a.clear_tip.text, i18n.STRINGS['tip_clear']['en'])

    def test_wrong_input_is_marked(self):
        a = self.a
        self.type_item(main='Speed', subs=[('Speed', '4'), ('Critical Hit Chance', '4'), ('Critical Hit Damage', '5'),
                                           ('Effectiveness', '5')])
        self.wait_calc()
        self.assertEqual(a.check.cget('text'), 'Check the values first.')
        self.assertEqual(a.pill.cget('text'), '● Check the values')
        self.assertEqual([str(b.cget('style')) for b in (a.main_box, a.rows[0]['box'], a.rows[1]['box'])],
                         ['Bad.Card.TCombobox', 'Bad.Card.TCombobox', 'Card.TCombobox'])
        a.main_box.set('Health')
        a.changed()
        self.wait_calc()
        self.assertEqual([str(b.cget('style')) for b in (a.main_box, a.rows[0]['box'])], ['Card.TCombobox'] * 2)
        self.assertEqual(a.view['state'], 'ok')
        a.rarity_box.set('Rare')
        a.changed()
        self.wait_calc()
        self.assertEqual(a.hint.cget('text'), 'A Rare item at +3 has 2 substats.')
        self.assertEqual([str(b.cget('style')) for b in (a.rarity_box, a.enhance_box)], ['Bad.SegTrack.TFrame'] * 2)

    def test_only_plain_digits(self):
        """isdigit() accepts '²' and '①' but int() raises on them."""
        a = self.a
        entry, var = a.rows[0]['entry'], a.rows[0]['var']
        for text in ('18²', '①', '³'):
            entry.delete(0, 'end')
            entry.insert(0, text)
            self.assertEqual(var.get(), '', text)
        entry.insert(0, '18')
        self.assertEqual(var.get(), '18')
        a.target_entry.delete(0, 'end')
        a.target_entry.insert(0, '6²')
        self.assertEqual(a.target_var.get(), '')
        a.target_entry.insert(0, '65')
        self.assertEqual(a.target_var.get(), '65')

    def test_dropdowns_show_every_row(self):
        a = self.a
        heights = [int(str(b.cget('height'))) for b in (a.main_box, a.rows[0]['box'])]
        self.assertEqual(heights, [11, 12])
        self.assertEqual(list(a.enhance_box.cget('values')), ['+0', '+3', '+6', '+9', '+12', '+15'])
        self.assertEqual(list(a.rarity_box.cget('values')), ['Epic', 'Heroic', 'Rare'])
        self.assertEqual(list(a.level_box.cget('values')), ['85', '88', '90'])

    def test_ui_polish_presets_legend_and_set_icon(self):
        a = self.a
        self.assertEqual(str(a.read_btn.cget('style')), 'Accent.TButton')
        a.set_target_preset(92)
        self.assertEqual(a.target_var.get(), '92')
        self.assertEqual([str(b.cget('style')) for b, _, _ in a.preset_btns],
                         ['Card.TButton', 'Card.TButton', 'Active.Card.TButton'])
        a.set_speed_preset(20)
        self.assertEqual(a.speed_target_var.get(), '20')
        self.assertEqual([str(b.cget('style')) for b, _, _ in a.speed_preset_btns],
                         ['Card.TButton', 'Card.TButton', 'Active.Card.TButton'])
        self.type_item(level='85', rarity='Epic', enhance='+15', main='Critical Hit Damage',
                       subs=[('Attack %', '16'), ('Critical Hit Chance', '12'), ('Speed', '8'), ('Health %', '6')])
        a.slot_box.set('Necklace')
        a.set_box.set('Destruction')
        a.changed()
        self.wait_calc()
        self.assertIn('Great ≥', a.legend_lbls[0].cget('text'))
        self.assertIn('Roll eff', a.sub_qual_note.cget('text'))
        self.assertIsNotNone(a.set_box.cget('image'))
        self.assertIsNotNone(a.slot_box.cget('image'))
        self.assertEqual([lbl.winfo_manager() for lbl in a.legend_lbls], ['grid', 'grid', 'grid'])
        a.clear()
        self.assertIsNone(a.set_box.cget('image'))
        self.assertIsNone(a.slot_box.cget('image'))
        self.assertIn('≥50% Keep', a.legend_lbls[0].cget('text'))

    def test_slot_and_set_picker_height_stays_constant(self):
        for picker, value in ((self.a.slot_box, 'Weapon'), (self.a.set_box, 'Attack')):
            with self.subTest(value=value):
                empty_height = picker.button.winfo_reqheight()
                picker.set(value)
                self.root.update_idletasks()
                self.assertIsNotNone(picker.cget('image'))
                self.assertEqual(picker.button.winfo_reqheight(), empty_height)

    def test_slot_and_set_icon_pickers(self):
        a = self.a
        slots_dir = os.path.join(os.path.dirname(app.__file__), 'assets', 'slots')
        for slot in score.SLOTS:
            self.assertTrue(os.path.isfile(os.path.join(slots_dir, f'{slot}.png')), slot)
            self.assertIsNotNone(a._get_slot_icon(slot))
        a.toggle_theme()
        for slot in score.SLOTS:
            self.assertIsNotNone(a._get_slot_icon(slot))
        self.assertEqual(len(app.SET_GRID_ORDER), 24)
        self.assertEqual(set(app.SET_GRID_ORDER), set(score.SETS))
        # Set 2-column popup: NO_DATA + 24 sets, no checkbuttons, clicking Speed selects & closes.
        a.set_box.open_popup()
        try:
            self.assertIsNotNone(a.set_box.popup)
            self.assertEqual(a.set_box.columns, 2)
            self.assertEqual([v for v, _ in a.set_box._popup_items], [app.NO_DATA] + list(app.SET_GRID_ORDER))
            self.assertFalse(any(isinstance(w, app.ttk.Checkbutton) for _, cell in a.set_box._popup_items for w in cell.winfo_children()))
            speed_cell = next(cell for v, cell in a.set_box._popup_items if v == 'Speed')
            a.set_box.popup.update()
            speed_cell.event_generate('<Button-1>', x=4, y=4)
            a.root.update()
            self.assertEqual(a.set_box.get(), 'Speed')
            self.assertIsNotNone(a.set_box.cget('image'))
            self.assertIsNone(a.set_box.popup)
        finally:
            a.set_box.close_popup()
        # Slot 1-column popup: NO_DATA + 6 slots with icons, clicking Armor auto-fills Defense main stat.
        a.slot_box.open_popup()
        try:
            self.assertIsNotNone(a.slot_box.popup)
            self.assertEqual(a.slot_box.columns, 1)
            self.assertEqual(len(a.slot_box._popup_items), 7)
            armor_cell = next(cell for v, cell in a.slot_box._popup_items if v == 'Armor')
            a.slot_box.popup.update()
            armor_cell.event_generate('<Button-1>', x=4, y=4)
            a.root.update()
            self.assertEqual(a.slot_box.get(), 'Armor')
            self.assertIsNotNone(a.slot_box.cget('image'))
            self.assertEqual(a.main_box.get(), 'Defense')
            self.assertIsNone(a.slot_box.popup)
        finally:
            a.slot_box.close_popup()

    def test_alone_shows_once_at_full_size(self):
        root = tk.Tk()
        root.attributes('-alpha', 0.0)
        try:
            states, shown = [], []
            root.deiconify = lambda: shown.append(root.minsize())
            real = app.dark_title_bar
            with mock.patch.object(app, 'dark_title_bar', lambda win, dark: (states.append(win.state()), real(win, dark))):
                b = app.App(root, settings=self.path)
            px = b.skin.px
            self.assertEqual(set(states), {'withdrawn'})
            self.assertEqual(shown, [(px(app.TOOL_SIZE[0]), px(app.TOOL_SIZE[1]))])
        finally:
            root.destroy()

    def test_vietnamese_and_theme(self):
        a = self.a
        self.type_item(subs=[('Speed', '4'), ('Critical Hit Chance', '5'), ('Critical Hit Damage', '6'), ('Attack %', '8')])
        self.wait_calc()
        a.set_language('vi')
        self.assertEqual(a.score_label.cget('text'), '38')
        self.assertEqual(a.score_cap.cget('text'), 'Điểm trang bị')
        self.assertIn('Fribbels: 31', a.fribbels_label.cget('text'))
        self.assertEqual(a.proj_cap.cget('text'), 'Dự đoán +15 (Reforge)')
        self.assertRegex(a.verdict_val.cget('text'), r'^[<>]?\d+%$')
        self.assertIn(a.advice.cget('text'), ('Nên cường hoá tiếp', 'Tuỳ bạn', 'Nên dừng'))
        self.assertIn('Giả lập 5,000 lần', a.plan_note.cget('text'))
        self.assertEqual(a.pill.cget('text'), '● Điểm 38')
        self.assertEqual(a.icons.tips['theme'].text, 'Chuyển sang nền tối')
        for widget, key, kw in a._texts:
            self.assertEqual(widget.cget('text'), i18n.t(key, **kw))
        a.toggle_theme()
        self.root.update()
        self.assertEqual(a.cfg['theme'], 'dark')
        self.assertEqual(a.icons.tips['theme'].text, 'Chuyển sang nền sáng')
        a.toggle_topmost()
        self.assertTrue(a.cfg['topmost'])
        self.assertEqual(str(a.icons.buttons['pin'].cget('style')), 'On.Icon.TButton')
        self.assertFalse(a.icons.buttons['sound'].winfo_manager())
        a.set_language('en')
        self.assertEqual(a.proj_cap.cget('text'), 'At +15 (Reforged)')

    def test_settings_kept(self):
        a = self.a
        self.type_item(rarity='Heroic', enhance='+6', main='Attack', subs=[('Speed', '7'), ('Effectiveness', '5'),
                                                                           ('Health %', '6')])
        a.target_var.set('70')
        self.wait_calc()
        self.assertEqual((a.view['state'], a.view['odd']), ('ok', False))
        a.close()
        with open(self.path, encoding='utf-8') as f:
            saved = json.load(f)
        self.assertEqual(saved['target_score'], 70)
        self.assertNotIn('target', saved)
        self.assertEqual(saved['item']['rarity'], 'Heroic')
        self.assertEqual(saved['item']['subs'][2], {'stat': 'hp_pct', 'value': 6})
        self.assertEqual(saved['item']['subs'][3], {'stat': None, 'value': None})
        self.root = tk.Tk()
        self.root.withdraw()
        b = app.App(self.root, settings=self.path)
        self.assertEqual((b.rarity_box.get(), b.enhance_box.get(), b.main_box.get()), ('Heroic', '+6', 'Attack'))
        self.assertEqual(b.rows[1]['var'].get(), '5')
        self.assertEqual(b.target_var.get(), '70')
        self.assertEqual(b.view['state'], 'ok')
        b.clear()
        self.assertEqual((b.enhance_box.get(), b.main_box.get(), b.rows[0]['box'].get()), ('+0', '', app.NO_DATA))
        self.assertEqual(b.rarity_box.get(), 'Heroic')
        self.assertEqual(b.pill.cget('text'), '● Type an item')

    def test_bad_settings_file(self):
        with open(self.path, 'w', encoding='utf-8') as f:
            json.dump({'theme': 'pink', 'target_score': 'x', 'item': {'level': 999, 'subs': [{'stat': 'luck', 'value': -1}]}},
                      f)
        cfg = app.load_settings(self.path)
        self.assertEqual((cfg['theme'], cfg['target_score'], cfg['item']['level']), ('dark', 85, 85))
        self.assertEqual(len(cfg['item']['subs']), app.ROWS)
        self.assertEqual(cfg['item']['subs'][0], {'stat': None, 'value': None})
        with open(self.path, 'w', encoding='utf-8') as f:
            json.dump({'theme': [], 'language': {}, 'item': {'level': 85.0, 'enhance': 3.0}}, f)
        cfg = app.load_settings(self.path)
        self.assertEqual((cfg['theme'], cfg['language'], cfg['item']['level'], cfg['item']['enhance']), ('dark', None, 85, 0))
        self.assertIs(type(cfg['item']['level']), int)
        with open(self.path, 'w', encoding='utf-8') as f:
            json.dump({'target': 60, 'item': {'enhance': 14}}, f)
        cfg = app.load_settings(self.path)
        self.assertEqual((cfg['target_score'], cfg['item']['enhance']), (85, 12))
        self.root.destroy()
        self.root = tk.Tk()
        self.root.withdraw()
        b = app.App(self.root, settings=self.path)
        self.assertEqual(b.level_box.get(), '85')
        os.remove(self.path)
        self.assertEqual(app.load_settings(self.path), app.DEFAULTS)

    def test_strings_have_both_languages(self):
        fields = lambda text: {name for _, name, _, _ in string.Formatter().parse(text) if name}
        for key, text in i18n.STRINGS.items():
            self.assertEqual(set(text), set(i18n.LANGUAGES), key)
            self.assertEqual(fields(text['en']), fields(text['vi']), key)

    def test_numbers_in_game_style(self):
        for key, text in i18n.STRINGS.items():
            for lang, s in text.items():
                self.assertNotRegex(s, r'\d\s+%', (key, lang))
                self.assertNotRegex(s, r'×\d+,\d', (key, lang))
        self.assertIn('Crit Chance ×1.6, Crit Damage ×1.14', i18n.STRINGS['help_score']['vi'])

    def test_slot_auto_main_presets_and_clear_lv90(self):
        a = self.a
        a.slot_box.set('Weapon')
        a.on_slot_selected()
        self.assertEqual(a.main_box.get(), 'Attack')
        a.set_target_preset(78)
        self.assertEqual((a.target_var.get(), a.cfg['target_score']), ('78', 78))
        a.speed_target_var.set('20')
        a.recalc()
        self.assertEqual(a.cfg['target_speed'], 20)
        a.level_box.set('90')
        a.clear()
        self.assertEqual((a.enhance_box.get(), a.slot_box.get(), a.set_box.get(), a.main_box.get()),
                         ('+15', app.NO_DATA, app.NO_DATA, ''))
        self.assertTrue(a.enhance_box.instate(['disabled']))
        self.assertEqual((a.target_var.get(), a.speed_target_var.get()), ('78', '20'))


def raised(message, depth=0):
    def fail(n):
        if n:
            fail(n - 1)
        raise ValueError(message)
    try:
        fail(depth)
    except ValueError as e:
        return type(e), e, e.__traceback__


class Report(unittest.TestCase):
    """Data, logs, settings and %LOCALAPPDATA% are temp folders; browser, clipboard, Explorer and dialogs are
    faked: nothing real is opened or sent."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, 'settings.json')
        self.boxes, self.answer = [], False
        for p in (mock.patch.object(app, 'DATA', self.tmp.name),
                  mock.patch.object(app, 'LOGS', os.path.join(self.tmp.name, 'logs')),
                  mock.patch.object(app, 'REPORT_SETTINGS', os.path.join(self.tmp.name, 'report-settings.txt')),
                  mock.patch.object(app, 'last_error', ''),
                  mock.patch.dict(os.environ, {'LOCALAPPDATA': os.path.join(self.tmp.name, 'local')}),
                  *sandbox_report(self),
                  mock.patch.object(app.messagebox, 'showerror', lambda *a, **k: self.boxes.append(a))):
            p.start()
            self.addCleanup(p.stop)
        report._prompts.clear()
        app.save_settings(dict(app.DEFAULTS, theme='light', language='en'), self.path)
        i18n.set_language('en')
        self.root = tk.Tk()
        self.root.withdraw()
        self.a = app.App(self.root, settings=self.path)

    def tearDown(self):
        for win in list(report._windows.values()):
            win.report.close()
        report._prompts.clear()
        try:
            if self.a.calc_job:
                self.a.root.after_cancel(self.a.calc_job)
        except tk.TclError:
            pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        self.tmp.cleanup()
        i18n.set_language('en')
        self.assertEqual(self.browser, [], 'webbrowser.open bị gọi')

    def tip(self, key):
        button = self.a.icons.buttons[key]
        button.event_generate('<Enter>')
        text = self.a.icons.link_tips[key].text
        button.event_generate('<Leave>')
        return text

    def pick(self, index):
        """tk_popup is faked: on Windows it blocks until the menu closes."""
        menus = []
        with mock.patch.object(tk.Menu, 'tk_popup', lambda menu, x, y, entry='': menus.append(menu)):
            self.a.icons.buttons['report'].invoke()
        self.assertEqual(len(menus), 1)
        menus[0].invoke(index)
        menus[0].destroy()

    def test_corner_buttons(self):
        bar = self.a.icons
        shown = [next(k for k, w in bar.buttons.items() if w is s) for s in bar.frame.pack_slaves()]
        self.assertEqual(shown, ['pin', 'theme', 'github', 'report', 'sponsor'])
        self.assertEqual(bar.links, ['github', 'report', 'sponsor'])
        self.assertNotIn('feedback', bar.buttons)
        self.assertEqual(str(bar.buttons['report'].cget('image')[0]), 'skin_icon_bug')
        self.assertEqual(self.tip('report'), 'Report a problem or send feedback')
        calls = []
        bar.report = calls.append
        for lang, labels in (('en', ['Report a problem…', 'Send feedback…', 'Check a report…']), ('vi', ['Báo lỗi…', 'Góp ý…', 'Tra cứu báo cáo…'])):
            self.a.set_language(lang)
            with mock.patch.object(tk.Menu, 'tk_popup', lambda m, x, y, entry='': None):
                menu = bar.report_menu()
            self.assertEqual([menu.entrycget(i, 'label') for i in range(menu.index('end') + 1)], labels)
            menu.invoke(0)
            menu.invoke(1)
            with mock.patch.object(report, 'open_status_page', lambda widget: calls.append('status') or True):
                menu.invoke(2)
            menu.destroy()
        self.assertEqual(calls, ['bug', 'idea', 'status'] * 2)
        self.assertEqual(self.tip('report'), 'Báo lỗi hoặc góp ý')

    def test_buttons_open_the_report_window(self):
        a = self.a
        a.rarity_box.set('Heroic')
        a.enhance_box.set('+6')
        a.target_var.set('75')
        a.recalc()
        self.pick(0)
        win = report.window('gear-check')
        rw = win.report
        self.assertEqual((rw.kind, rw.lang, rw.c, win.title()), ('bug', 'en', app.PALETTES['light'], 'Report a problem'))
        lines = rw.details.split('\n')
        self.assertRegex(lines[0], r'^Windows: ')
        self.assertEqual(lines[1:], ['Target score: 75', 'Item: Heroic, level 85, +6', 'App: from source, language en, theme light'])
        self.assertIn('attach', rw.widgets)
        self.assertNotIn('file_pictures', rw.widgets)
        self.assertNotIn('intro', rw.widgets)
        self.assertEqual(rw.widgets['summary_label'].cget('text'), 'Summary')
        self.assertEqual(rw.widgets['details_box'].master.winfo_manager(), '')
        for w in (a.root, rw.win):
            w.attributes('-alpha', 0.0)
        a.root.deiconify()
        rw.win.update()
        rw.widgets['details_toggle'].event_generate('<Button-1>')
        self.assertEqual(rw.widgets['details_box'].master.winfo_manager(), 'pack')
        self.assertEqual(rw.widgets['details_toggle'].cget('text'), 'Hide ▾')
        rw.github()
        end = time.time() + 10
        while rw.file_job and time.time() < end:
            rw.win.update()
            time.sleep(0.02)
        self.assertEqual((self.opened, self.revealed), ([rw.url], [rw.file]))
        self.assertTrue(rw.url.startswith(report.ISSUE_URL + '?template=bug.yml&title=%5BGear%20Check%5D%20&tool=Gear%20Check&'
                                          'version=' + app.VERSION + '&env='), rw.url)
        self.assertIn('Item%3A%20Heroic%2C%20level%2085%2C%20%2B6', rw.url)
        self.assertEqual(self.copied, [report.full_text(a.ctx, 'en')])
        a.set_language('vi')
        self.pick(1)
        idea = report.window('gear-check').report
        self.assertEqual((idea.kind, idea.lang, idea.win.title()), ('idea', 'vi', 'Góp ý'))
        self.assertFalse(win.winfo_exists())
        a.target_var.set('')
        a.recalc()
        a.toggle_theme()
        self.pick(0)
        rw = report.window('gear-check').report
        self.assertEqual((rw.kind, rw.lang, rw.c), ('bug', 'vi', app.PALETTES['dark']))
        self.assertIn('\nTarget score: not set\n', rw.details)

    def test_unexpected_error_asks_once_per_session(self):
        app.report_error(*raised('bad level', depth=4))
        self.assertEqual(self.asked, [('Gear Check', report.text('ask_error', 'en', error='ValueError: bad level'), 'error')])
        self.assertEqual(self.boxes, [])
        self.assertIsNone(report.window('gear-check'))
        self.assertTrue(app.last_error.startswith('ValueError: bad level\n  File "'), app.last_error)
        self.assertEqual(app.last_error.count('  File "'), 3)
        self.assertEqual(self.a.ctx['last_error'](), app.last_error)
        app.report_error(*raised('second'))
        self.assertEqual(len(self.asked), 2)
        self.assertEqual(self.boxes, [])
        with open(os.path.join(self.tmp.name, 'logs', 'app_error.log'), encoding='utf-8') as f:
            self.assertEqual(f.read().count('Traceback (most recent call last):'), 2)
        report._prompts.clear()
        with mock.patch.object(report, 'ask_after_error', side_effect=tk.TclError('broken')):
            app.report_error(*raised('third'))
        self.assertEqual(len(self.boxes), 1)

    def test_yes_opens_the_report_with_the_error(self):
        self.answer = True
        self.a.set_language('vi')
        app.report_error(*raised('bad level'))
        self.assertEqual(self.asked[0][1], report.text('ask_error', 'vi', error='ValueError: bad level'))
        rw = report.window('gear-check').report
        self.assertEqual((rw.kind, rw.lang), ('bug', 'vi'))
        self.assertIn('\nLast error: ValueError: bad level\n  File "', rw.details)
        self.assertNotIn(os.environ['USERPROFILE'], rw.details)
        rw.github()
        end = time.time() + 10
        while rw.file_job and time.time() < end:
            rw.win.update()
            time.sleep(0.02)
        self.assertTrue(self.opened[0].startswith(report.ISSUE_URL + '?template=bug.yml&title=%5BGear%20Check%5D%20&tool=Gear%20Check&'))
        self.assertIn('\nLast log lines:\n--- ', self.copied[0])
        self.assertIn('\nFull last error:\nValueError: bad level\n', self.copied[0])

    def test_report_file(self):
        a = self.a
        a.main_box.set('Health')
        a.rows[0]['box'].set('Speed')
        a.rows[0]['var'].set('4')
        a.target_var.set('')
        a.recalc()
        a.cfg['language'] = 'Nguyễn'
        got = {}
        worker = threading.Thread(target=lambda: got.update(files=a.ctx['make_file']()))
        worker.start()
        worker.join(10)
        self.assertEqual(got.get('files'), [('settings.txt', app.REPORT_SETTINGS)])
        with open(app.REPORT_SETTINGS, encoding='utf-8') as f:
            self.assertEqual(f.read().split('\n'),
                             ['topmost: false', 'source: steam', 'mode: single', 'bulk_levels: 85,88',
                              'target: none', 'speed_chase: true', 'target_speed: 17', 'level: 85',
                              'rarity: Epic', 'enhance: 0', 'slot: none', 'set: none', 'mod: none', 'main: hp',
                              'sub1_stat: spd', 'sub1_value: 4']
                             + [f'sub{i}_{part}: none' for i in range(2, 5) for part in ('stat', 'value')] + [''])
        a.cfg['language'] = 'en'
        app.log_error('Traceback (most recent call last):\n  File "' + os.path.join(os.environ['USERPROFILE'], 'x.py')
                      + '", line 1\nValueError: x')
        path = report.make_zip(a.ctx)
        self.assertEqual(os.path.dirname(path), os.path.join(self.tmp.name, 'reports'))
        self.assertRegex(os.path.basename(path), r'^Arkysuite-gear-check-report-\d{8}-\d{6}\.zip$')
        with zipfile.ZipFile(path) as z:
            self.assertEqual(sorted(z.namelist()), ['details.txt', 'logs/app_error.log', 'settings.txt'])
            log, details = (z.read(name).decode('utf-8') for name in ('logs/app_error.log', 'details.txt'))
        self.assertRegex(log.splitlines()[0], rf'^--- \d{{4}}-\d\d-\d\d \d\d:\d\d:\d\d Arkysuite {app.VERSION}$')
        self.assertEqual(log.splitlines()[1:], ['Traceback (most recent call last):', '  File "%USERPROFILE%\\x.py", line 1',
                                                'ValueError: x'])
        self.assertNotIn(os.environ['USERPROFILE'], log + details)
        self.assertIn('\nLast log lines:\n--- ', details)

    def test_window_fits_at_100_and_150_percent(self):
        filled_cases = (
            item(level=85, rarity='Epic', enhance=6, slot='ring', gear_set='Destruction', main='atk',
                 subs=[('spd', 10), ('eff', 6), ('res', 6), ('hp', 170)]),
            item(level=85, rarity='Epic', enhance=15, slot='ring', gear_set='Destruction', main='atk',
                 subs=[('atk_pct', 28), ('cc', 14), ('cd', 15), ('eff', 6)]),
        )
        for scaling, scale in ((96 / 72, 1.0), (2.0, 1.5)):
            root = tk.Tk()
            root.withdraw()
            root.tk.call('tk', 'scaling', scaling)
            try:
                b = app.App(root, settings=self.path)
                px = b.skin.px
                self.assertAlmostEqual(b.skin.scale, scale, places=2)
                self.assertEqual(len(b.icons.frame.pack_slaves()), 5)
                room = px(app.TOOL_SIZE[0]) - px(app.MARGIN[0]) - px(app.MARGIN[2])
                for lang in i18n.LANGUAGES:
                    b.set_language(lang)
                    for color, text in (('muted', i18n.t('st_enter')), ('warn', i18n.t('st_check')),
                                        ('accent', i18n.t('st_score', score=numfmt.number(3020)))):
                        b.show_status(color, text)
                        root.update_idletasks()
                        what = (scale, lang, text)
                        self.assertLessEqual(b.pill.winfo_reqwidth() + px(24) + b.icons.frame.winfo_reqwidth(), room, what)
                        self.assertLessEqual(root.winfo_reqwidth(), px(app.TOOL_SIZE[0]), what)
                        self.assertLessEqual(root.winfo_reqheight(), px(app.TOOL_SIZE[1]), what)
                    for case in filled_cases:
                        b.show_item(case)
                        b.target_var.set('92')
                        b.recalc()
                        if b.more_section.opened:
                            b.more_section.toggle()
                        root.update_idletasks()
                        what = (scale, lang, 'single', case['enhance'], 'closed')
                        self.assertLessEqual(root.winfo_reqwidth(), px(app.TOOL_SIZE[0]), what)
                        self.assertLessEqual(root.winfo_reqheight(), px(app.TOOL_SIZE[1]), what)
                        b.more_section.toggle()
                        if b.mod_stat_box.cget('values') and len(b.mod_stat_box.cget('values')) > 1:
                            b.mod_stat_box.current(1)
                            b.update_mod_preview()
                        root.update_idletasks()
                        what = (scale, lang, 'single', case['enhance'], 'open')
                        self.assertLessEqual(root.winfo_reqwidth(), px(app.TOOL_SIZE[0]), what)
                        self.assertLessEqual(root.winfo_reqheight(), px(app.TOOL_SIZE[1]), what)
                        b.more_section.toggle()
                    b.show_mode('bulk')
                    s1 = [('spd', 6), ('hp_pct', 8), ('def', 28)]
                    c1 = bulk.BulkCell(0, 85, 'Heroic', 4, 'hp', score.main_shown('hp', 85, 4), s1,
                                       [2, 1, 1], [3, 0, 0], score.game_score('hp', s1, 85, 4), sub4_locked=True)
                    b.bulk_grid = bulk.BulkGrid((c1,) + (None,) * (bulk.GRID_SLOTS - 1))
                    b.bulk_selected = 0
                    b.evaluate_bulk()
                    b.render()
                    root.update_idletasks()
                    what = (scale, lang, 'bulk')
                    self.assertLessEqual(root.winfo_reqwidth(), px(app.TOOL_SIZE[0]), what)
                    self.assertLessEqual(root.winfo_reqheight(), px(app.TOOL_SIZE[1]), what)
                    b.show_mode('single')
            finally:
                root.destroy()


class Docs(unittest.TestCase):
    def test_readmes_quote_the_app(self):
        folder, texts = os.path.dirname(HERE), {}
        for lang, name in (('en', 'README.md'), ('vi', os.path.join('docs', 'README.vi.md'))):
            with open(os.path.join(folder, name), encoding='utf-8') as f:
                texts[lang] = ' '.join(f.read().split())
        has = lambda lang, part: self.assertTrue(part in texts[lang], f'{lang}: thiếu {part!r}')
        try:
            for lang in texts:
                i18n.set_language(lang)
                for key in ('card_item', 'card_target', 'card_verdict', 'card_sub_quality', 'more_details',
                            'lbl_target', 'adv_keep', 'adv_maybe', 'adv_stop',
                            'verdict_great', 'verdict_good', 'verdict_weak', 'check_first', 'lbl_enhance'):
                    has(lang, f'*{i18n.t(key)}*')
                has(lang, '*{}*'.format(i18n.t('hint_odd_stat', stat='Speed', value='40', level=85, rarity='Epic', enhance=15)))
                for key in ('tip_report', 'menu_report', 'menu_feedback'):
                    has(lang, f'*{support.text(key, lang)}*')
        finally:
            i18n.set_language('en')
        self.assertEqual(texts['en'].count('(introduced in 1.4.0)'), 1)
        self.assertEqual(texts['vi'].count('(ra mắt ở bản 1.4.0)'), 1)
        has('en', 'The bug button in the top right corner, *Report a problem or send feedback*, opens a menu with '
                  '*Report a problem…* and *Send feedback…*')
        has('vi', 'Nút hình con bọ ở góc trên bên phải, *Báo lỗi hoặc góp ý*, mở một menu có *Báo lỗi…* và *Góp ý…*')
        self.assertNotIn('speech bubble', texts['en'])
        self.assertNotIn('bong bóng chat', texts['vi'])
        has('en', 'they open a small window where you write and press **Send** (it goes straight to the developer, not public), '
                  'or use the link to report publicly on GitHub.')
        has('vi', 'chúng mở một cửa sổ nhỏ để bạn viết rồi bấm **Gửi** (đi thẳng tới tác giả, không công khai), hoặc dùng liên '
                  'kết để báo công khai trên GitHub.')
        has('en', 'Nothing is sent until you press **Send**.')
        has('vi', 'Chưa có gì được gửi cho tới khi bạn bấm **Gửi**.')
        for lang, text in texts.items():
            for old in ('the report page', 'trang báo lỗi', 'send privately', 'gửi riêng', 'coming soon', 'sắp có'):
                self.assertNotIn(old, text, lang)
        has('en', 'a Heroic item its 4th substat at +12, a Rare item its 3rd at +9 and its 4th at +12')
        has('vi', 'đồ Heroic có chỉ số phụ thứ 4 ở +12, đồ Rare có chỉ số thứ 3 ở +9 và thứ 4 ở +12')
        has('en', 'When they fit no enhancement at all, the red border is on the values.')
        has('vi', 'Khi chúng không khớp với mức cường hoá nào, viền đỏ nằm ở các giá trị.')
        target = app.DEFAULTS['target_score']
        has('en', f'**Target score** ({target} by default, with presets **Early 78**, **Mid 85**, **Late 92**)')
        has('vi', f'**Điểm mục tiêu** (mặc định {target}, kèm 3 nút chọn nhanh **Đầu 78**, **Giữa 85**, **Cuối 92**)')
        has('en', 'The enhancement list has only +0, +3, +6, +9, +12 and +15')
        has('vi', 'Ô cường hoá chỉ có +0, +3, +6, +9, +12 và +15')
        for lang, sep in (('en', '.'), ('vi', ',')):
            for stat, name in (('atk', 'Attack'), ('hp', 'Health'), ('spd', 'Speed')):
                has(lang, f'| {name} | {str(score.MAIN_WEIGHTS[stat]).replace(".", sep)} |')
            has(lang, f'| Speed | {score.SUB_WEIGHTS["spd"]} |')
            has(lang, '| 2/21 |')
            self.assertNotIn('The main stat does not count', texts[lang])
            self.assertNotIn('Chỉ số chính không được tính', texts[lang])


if __name__ == '__main__':
    unittest.main(verbosity=1)
