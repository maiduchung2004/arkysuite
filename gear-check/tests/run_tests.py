"""python tests/run_tests.py

Test điểm, số lần roll, reforge, giả lập (score.py) và giao diện (app.py) với file cài đặt tạm, không đụng tới cài đặt thật."""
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
from unittest import mock

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(HERE)), 'tests'))     # tests/fakes.py ở gốc repo
import app      # noqa: E402
import i18n     # noqa: E402
import numfmt   # noqa: E402
import report   # noqa: E402
import score    # noqa: E402
import support  # noqa: E402
from fakes import sandbox_report    # noqa: E402

sys.stdout.reconfigure(encoding='utf-8')      # in được tiếng Việt cả khi đầu ra bị chuyển sang tệp / ống (pipe)


def item(level=85, rarity='Epic', enhance=0, main='atk', subs=()):
    rows = [{'stat': s, 'value': v} for s, v in subs]
    return {'level': level, 'rarity': rarity, 'enhance': enhance, 'main': main,
            'subs': rows + [{'stat': None, 'value': None}] * (app.ROWS - len(rows))}


def fresh(stat, value, rarity):
    """Chỉ số phụ của trang bị +0 có `stat` = `value`, thêm chỉ số % ở giữa khoảng cho đủ số chỉ số phụ của độ hiếm."""
    others = [s for s in ('eff', 'res', 'hp_pct', 'def_pct') if s != stat]
    return [(stat, value)] + [(s, 6) for s in others][:score.START_SUBS[rarity] - 1]


class Score(unittest.TestCase):
    def test_game_score_by_hand(self):
        """Equipment Score của hai món trong game (ô chi tiết của món, ảnh 08/12), tính tay."""
        # Defense 300 (cấp 85, +15): Effect Resistance 19 + Crit Chance 9 × 1.6 + Defense % 16 + Speed 6 × 2 = 61.4, chỉ số
        # chính 300 × 26/310 = 25.16 -> 86.56: game hiện 86; Gear Check cũ chỉ tính chỉ số phụ theo Fribbels: 61
        subs = [('res', 19), ('cc', 9), ('def_pct', 16), ('spd', 6)]
        self.assertEqual(score.game_score('def', subs, 85, 15), 86)
        self.assertEqual(score.fribbels_score(subs), 61)
        # Attack 515 (cấp 88, +15): 9 + 9 + 15 × 2 + 12 × 1.6 = 67.2, 515 × 0.0498 = 25.647 -> 92.847: 92
        self.assertEqual(score.game_score('atk', [('hp_pct', 9), ('atk_pct', 9), ('spd', 15), ('cc', 12)], 88, 15), 92)
        self.assertEqual(score.game_score(None, [], 85, 0), 0)

    def test_game_scores_of_real_items(self):
        """208 món trong ảnh chụp túi đồ (cấp 85, 88, 90; +0 tới +15; mọi chỉ số chính): chỉ số chính tool tính ra đúng số game
        hiện, và Equipment Score đúng từng món."""
        with open(os.path.join(HERE, 'fixtures', 'game_scores.json'), encoding='utf-8') as f:
            cards = json.load(f)
        self.assertEqual(len(cards), 208)
        self.assertEqual({c['main'] for c in cards}, set(score.STATS))
        for c in cards:
            subs = [tuple(s) for s in c['subs']]
            self.assertEqual(score.main_shown(c['main'], c['level'], c['enhance']), c['main_shown'], c)
            self.assertEqual(score.game_score(c['main'], subs, c['level'], c['enhance']), c['score'], c)

    def test_main_values(self):
        """Chỉ số chính như game hiện: giá trị ở +0 × hệ số của mức cường hoá; % làm tròn, Speed và chỉ số cố định bỏ phần lẻ."""
        cases = [('spd', 85, 0, 8), ('spd', 85, 3, 12), ('spd', 85, 6, 17), ('spd', 85, 12, 28), ('spd', 88, 15, 45),
                 ('atk', 88, 0, 103), ('atk', 85, 6, 220), ('def', 88, 4, 111), ('def', 85, 10, 180),
                 ('atk_pct', 85, 9, 34), ('hp_pct', 88, 3, 21), ('cc', 85, 15, 55), ('cd', 88, 15, 70),
                 ('hp', 85, 15, 2700), ('hp', 88, 15, 2765), ('hp', 90, 15, 2835), ('atk', 90, 15, 525), ('eff', 90, 15, 65)]
        for main, level, enhance, shown in cases:
            self.assertEqual(score.main_shown(main, level, enhance), shown, (main, level, enhance))
        self.assertAlmostEqual(score.main_value('spd', 85, 6), 17.6)       # điểm tính theo giá trị thật, không phải 17
        self.assertEqual(score.ENHANCE_STEPS, (0, 3, 6, 9, 12, 15))

    def test_fribbels_score(self):
        # Speed 18 × 2 = 36, Crit Chance 12 × 1.6 = 19.2, Crit Damage 21 × 8/7 = 24, Attack % 8 = 8 -> 87.2
        self.assertEqual(score.fribbels_score([('spd', 18), ('cc', 12), ('cd', 21), ('atk_pct', 8)]), 87)
        self.assertEqual(score.fribbels_score([]), 0)
        self.assertEqual(score.fribbels_score([('def', 62), ('eff', 10)]), 20)      # Defense 4.99 / 31: 9.98 + 10
        # Attack 3.46 / 39, Health 3.09 / 174 (Equipment Score: 0.095, 0.02 -> 10, 20)
        self.assertEqual(score.fribbels_score([('atk', 100)]), 9)                   # 8.87
        self.assertEqual(score.fribbels_score([('hp', 1000)]), 18)                  # 17.76

    def test_flat_stats(self):
        """Chỉ số cố định trong Equipment Score: Attack 0.095, Defense 2/15, Health 0.02 mỗi điểm (khác Fribbels)."""
        self.assertEqual(score.game_score(None, [('atk', 40)], 85, 0), 3)                   # 3.8
        self.assertEqual(score.game_score(None, [('def', 30)], 85, 0), 4)                   # 4.0
        self.assertEqual(score.game_score(None, [('hp', 200), ('eff', 10)], 85, 0), 14)     # 4.0 + 10

    def test_roll_ranges(self):
        self.assertEqual(score.roll_range('spd', 85), (2, 5))                 # Epic: Speed 5 rất hiếm
        self.assertEqual(score.roll_range('eff', 88), (5, 9))
        self.assertEqual(score.roll_range('atk', 85, 'Epic'), (33, 46))
        self.assertEqual(score.roll_range('atk', 85, 'Normal'), (29, 42))     # Good, Normal: bảng Rare như Fribbels
        self.assertEqual(score.roll_range('atk_pct', 85, 'Normal'), (4, 7))
        self.assertEqual(score.roll_range('cc', 90), (3, 5))                  # cấp 90: bảng cấp 85
        values, probs = score.roll_table('spd', 88, 'Epic')                   # khả năng của từng giá trị, tổng bằng 1
        self.assertEqual(values, (3, 4, 5))
        self.assertAlmostEqual(sum(probs), 1)
        self.assertLess(probs[2], 0.01)

    def test_single_roll_bounds(self):
        """Nhỏ nhất / lớn nhất của một lần roll theo bảng Fribbels (itemSimulator.js): đúng biên thì hợp lệ, lệch 1 thì không."""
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
        # các trường hợp bị báo nhầm trước đây: Epic 85 Health 314 (2 lần roll), Epic 88 Attack 37
        self.assertFalse(score.infer_rolls([('hp', 314), ('cc', 4), ('cd', 5), ('eff', 5)], 'Epic', 3, 85)[1])
        self.assertFalse(score.infer_rolls([('atk', 37), ('cc', 4), ('cd', 5), ('eff', 5)], 'Epic', 0, 88)[1])
        # cấp 90: Crit Chance nhỏ nhất là 3 + 1 (reforge)
        lv90 = [('spd', 22), ('cc', 5), ('atk_pct', 8), ('cd', 7)]
        self.assertFalse(score.infer_rolls(lv90, 'Epic', 15, 90)[1])
        self.assertTrue(score.infer_rolls([('spd', 22), ('cc', 3), ('atk_pct', 8), ('cd', 7)], 'Epic', 15, 90)[1])

    def test_substats_by_rarity(self):
        # chỉ số phụ còn thiếu đến ở các lần roll cuối (+0, +3, +6, +9, +12, +15)
        self.assertEqual([score.expected_subs(r, 0) for r in ('Normal', 'Good', 'Rare', 'Heroic', 'Epic')], [0, 1, 2, 3, 4])
        steps = range(0, 16, 3)
        self.assertEqual([score.expected_subs('Heroic', e) for e in steps], [3, 3, 3, 3, 4, 4])     # thứ 4 ở +12
        self.assertEqual([score.expected_subs('Rare', e) for e in steps], [2, 2, 2, 3, 4, 4])       # +9 và +12
        self.assertEqual([score.expected_subs('Good', e) for e in steps], [1, 1, 2, 3, 4, 4])       # +6, +9, +12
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
        self.assertEqual(sum(n - 1 for n in rolls), 5)                      # Epic +15: 5 lần nâng
        self.assertIn(rolls[0], (5, 6))                                     # Speed 18: 4 tới 6 lần roll; 6 dễ xảy ra nhất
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
        self.assertEqual((rolls, odd), ([4, 1, 1, 1], False))               # 3 lần nâng (+3, +6, +9), +12 thêm chỉ số thứ 4

    def test_infer_rolls_odd(self):
        self.assertTrue(score.infer_rolls([('spd', 20), ('cc', 4), ('cd', 5), ('eff', 5)], 'Epic', 0, 85)[1])
        self.assertTrue(score.infer_rolls([('spd', 3), ('cc', 4), ('cd', 5), ('eff', 5)], 'Epic', 15, 85)[1])
        # misfits: chỉ ra đúng giá trị không khớp với số lần roll nào; cả bộ sai (mức cường hoá) thì rỗng
        self.assertEqual(score.misfits([('spd', 20), ('cc', 4), ('cd', 5), ('eff', 5)], 'Epic', 0, 85), [0])
        self.assertEqual(score.misfits([('spd', 3), ('cc', 4), ('cd', 5), ('eff', 5)], 'Epic', 15, 85), [])

    def test_infer_rolls_level_90(self):
        # đồ cấp 90 = cấp 85 +15 đã reforge: Speed 22 = 6 lần roll (18) + 4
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
        self.assertTrue((a[:-1] <= a[1:]).all())                            # đã sắp xếp
        self.assertGreater(a.min(), score.game_score('hp', subs, 85, 3))     # 4 lần nâng + reforge luôn tăng điểm

    def test_simulate_matches_final_score(self):
        """Mỗi lượt giả lập cho đúng final_score của món đồ +15 đó: đồ cấp 85 sau reforge (chỉ số phụ cộng phần reforge, chỉ
        số chính của cấp 90), đồ cấp 88 không reforge."""
        subs = [('spd', 4), ('cc', 5), ('cd', 6), ('atk', 40)]
        for level in (85, 88):
            sim = score.simulate('hp', subs, 'Epic', 9, level, trials=300, seed=3)
            stat, value, count = score.roll_out('hp', subs, 'Epic', 9, level, trials=300, seed=3)
            want = sorted(score.final_score('hp', [(score.STATS[s], v) for s, v in zip(st, va)], list(co), level, 15)
                          for st, va, co in zip(stat, value, count))
            self.assertEqual(list(sim), want, level)

    def test_simulate_adds_new_substats(self):
        a = score.simulate('spd', [('spd', 4)], 'Good', 0, 88, trials=2000)  # Speed là chỉ số chính: không bao giờ được thêm
        self.assertEqual(len(a), 2000)
        b = score.simulate('hp', [], 'Normal', 0, 85, trials=2000)
        self.assertGreater(b.min(), 0)
        stat, value, count = score.roll_out('spd', [('cc', 4)], 'Good', 0, 88, trials=2000)
        self.assertFalse((stat[:, 1:] == score.STATS.index('spd')).any())
        self.assertTrue(all(len(set(row)) == 4 for row in stat))             # không trùng chỉ số đã có
        self.assertTrue((value > 0).all())

    def test_new_substats_come_last(self):
        """Chỉ số phụ còn thiếu đến ở các lần roll cuối: Heroic thêm cái thứ 4 ở +12, nên ở +15 nó có nhiều nhất 2 lần roll;
        Rare thêm ở +9 và +12; Good ở +6, +9, +12. Chỉ số mới không trùng chỉ số chính hay chỉ số đã có."""
        stat, value, count = score.roll_out('atk', [('spd', 4), ('cc', 4), ('cd', 5)], 'Heroic', 0, 85, trials=3000)
        self.assertEqual(set(count[:, 3]), {1, 2})                           # có ở +12, có thể được nâng ở +15
        self.assertAlmostEqual((count[:, 3] == 2).mean(), 0.25, delta=0.04)
        self.assertEqual(set(count.sum(axis=1)), {8})                        # 4 chỉ số + 4 lần nâng
        self.assertFalse((stat == score.STATS.index('atk')).any())
        self.assertTrue(all(len(set(row)) == 4 for row in stat))
        stat, value, count = score.roll_out('hp', [('spd', 4), ('cc', 4)], 'Rare', 0, 85, trials=3000)
        self.assertTrue((count[:, 2:] <= 2).all() and (count[:, 2:].sum(axis=1) <= 3).all())
        self.assertEqual(set(count.sum(axis=1)), {7})
        stat, value, count = score.roll_out('hp', [('spd', 3)], 'Good', 0, 85, trials=3000)
        self.assertTrue((count[:, 0] >= 2).all())                            # lần +3 nâng chỉ số có sẵn
        self.assertTrue((count[:, 1:] <= 2).all())
        self.assertEqual(set(count.sum(axis=1)), {6})
        # món Heroic nhập ở +6 (3 chỉ số phụ): chỉ số thứ 4 vẫn đến ở +12
        stat, value, count = score.roll_out('atk', [('spd', 10), ('cc', 5), ('cd', 6)], 'Heroic', 6, 85, trials=2000)
        self.assertEqual(set(count[:, 3]), {1, 2})
        self.assertEqual(set(count.sum(axis=1)), {8})

    def test_simulate_uses_roll_chances(self):
        """Lần roll cuối của một món Epic cấp 88 ở +12, so với cách tính tay theo bảng Fribbels: Speed 5 chỉ có 0.5%."""
        subs = [('spd', 18), ('cc', 4), ('cd', 6), ('eff', 6)]                 # 55.26 điểm; Speed đã có 5 lần roll
        a = score.simulate('atk_pct', subs, 'Epic', 12, 88, trials=20000)
        # ở +15: chỉ số chính Attack % 65 × 0.4 = 26, cộng lại 81.26. Đạt 90 khi lần cuối cộng từ 8.75 điểm: Speed +5 (0.00498),
        # Crit Chance +6 (0.25), Crit Damage +8 (0.2) hoặc Effectiveness +9 (0.2); mỗi chỉ số phụ có khả năng 1/4
        self.assertAlmostEqual(score.chance(a, 90), 0.25 * (0.00498 + 0.25 + 0.2 + 0.2), delta=0.01)
        self.assertEqual(score.chance(a, 92), 0)
        self.assertEqual((a.min(), a.max()), (85, 91))      # Crit Damage +4: 85.83; Speed +5: 91.26 (cấp 88: không reforge)

    def test_simulate_at_15_is_one_value(self):
        subs = [('spd', 18), ('cc', 4), ('atk_pct', 7), ('cd', 6)]
        a = score.simulate('hp', subs, 'Epic', 15, 85)
        self.assertEqual(len(a), 1)
        # đồ cấp 85: sau reforge, chỉ số chính thành của cấp 90 (Health 2835)
        self.assertEqual(a[0], score.game_score('hp', score.reforge(subs, [6, 1, 1, 1]), 90, 15))
        self.assertEqual(a[0], 94)
        self.assertEqual(score.simulate('hp', subs, 'Epic', 15, 88)[0], score.game_score('hp', subs, 88, 15))   # không reforge

    def test_simulate_is_fast(self):
        start = time.perf_counter()
        score.simulate('hp', [], 'Normal', 0, 85)
        score.simulate('hp', [('spd', 3), ('cc', 4), ('cd', 5), ('eff', 6)], 'Epic', 0, 85)
        self.assertLess(time.perf_counter() - start, 0.15)

    def test_chance_and_advice(self):
        a = score.simulate('hp', [('spd', 3), ('cc', 4), ('cd', 5), ('eff', 6)], 'Epic', 0, 85)
        chances = [score.chance(a, x) for x in range(0, 120, 5)]
        self.assertTrue(all(x >= y for x, y in zip(chances, chances[1:])))  # mục tiêu cao hơn: khả năng không tăng
        self.assertEqual(chances[0], 1)
        self.assertEqual(score.chance(a, 999), 0)
        self.assertLessEqual(score.percentile(a, 10), score.percentile(a, 50))
        # lời khuyên theo số % nguyên đang hiện
        self.assertEqual([score.advise(p) for p in (90, 50, 49, 20, 19)],
                         [score.KEEP, score.KEEP, score.MAYBE, score.MAYBE, score.STOP])

    def test_chance_is_exact(self):
        self.assertEqual(score.chance(np.arange(5000.0), 4000), 0.2)          # 1000 trên 5000: đúng 20%, không phải 19.99…%


class Evaluate(unittest.TestCase):
    def setUp(self):
        i18n.set_language('en')

    def test_incomplete_and_bad(self):
        self.assertEqual(app.evaluate(item(main=None, subs=[('spd', 4)]), 60)['state'], 'incomplete')
        self.assertEqual(app.evaluate(item(main=None, subs=[('spd', 4), ('cc', 4)]), 60)['hint'], ('hint_fill', {'n': 4}))
        # đã chọn chỉ số chính: chỉ nhắc chỉ số phụ
        self.assertEqual(app.evaluate(item(subs=[('spd', 4), ('cc', 4)]), 60)['hint'], ('hint_fill_subs', {'n': 4}))
        got = app.evaluate(item(subs=[('spd', 4), ('spd', 3), ('cc', 4), ('cd', 5)]), 60)
        self.assertEqual((got['hint'][0], got['marks']), ('hint_same', {'stat0', 'stat1'}))
        got = app.evaluate(item(main='spd', subs=[('spd', 4)]), 60)
        self.assertEqual((got['hint'][0], got['marks']), ('hint_same', {'stat0', 'main'}))
        got = app.evaluate(item(rarity='Rare', subs=[('spd', 4), ('cc', 4), ('cd', 5)]), 60)
        self.assertEqual((got['state'], got['hint']), ('bad', ('hint_too_many', {'rarity': 'Rare', 'enhance': 0, 'n': 2})))
        self.assertEqual(got['marks'], {'rarity', 'enhance'})
        # có giá trị ở dòng chưa chọn chỉ số (dù đã đủ chỉ số phụ): nhắc chọn chỉ số, không bảo điền thêm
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
        """Món Heroic từ +3 tới +11 có 3 chỉ số phụ, Rare +3 và +6 có 2, +9 có 3, Good +3 có 1, +6 có 2: đều chấm được."""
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
        self.assertEqual(got['hint'], ('hint_fill_subs', {'n': 4}))              # +12: Heroic đã có đủ 4

    def test_impossible_values(self):
        """Giá trị không thể có: không số roll, khả năng, lời khuyên hay đánh giá (không bao giờ 'Great'); nói cần kiểm tra gì."""
        # Cường hoá còn ở +15 của món trước, món mới ở +0: từng giá trị đều có thể có, cả bộ thì không
        got = app.evaluate(item(enhance=15, main='hp', subs=[('spd', 4), ('cc', 4), ('cd', 5), ('eff', 5)]), 20)
        self.assertEqual((got['state'], got['odd']), ('ok', True))
        self.assertEqual(got['hint'], ('hint_odd', {'level': 85, 'rarity': 'Epic', 'enhance': 15}))
        self.assertEqual(got['marks'], {'enhance'})
        for key in ('verdict', 'final', 'reforged', 'sim', 'chance', 'advice'):
            self.assertNotIn(key, got)
        self.assertEqual(got['rolls'], {})
        # món đã cường hoá nhập khi ô Cường hoá còn ở +0 (Xoá đưa nó về +0): Speed 18 không thể là một lần roll, nhưng cả bộ
        # khớp với một mức cao hơn, nên viền đỏ ở ô Cường hoá, không ở các giá trị đúng
        for rarity, subs in (('Epic', [('spd', 18), ('cc', 4), ('atk_pct', 7), ('cd', 6)]),
                             ('Heroic', [('spd', 12), ('cc', 4), ('cd', 6)])):          # Heroic +6: 3 chỉ số phụ
            got = app.evaluate(item(rarity=rarity, enhance=0, main='hp', subs=subs), 60)
            self.assertEqual(got['hint'], ('hint_odd', {'level': 85, 'rarity': rarity, 'enhance': 0}), rarity)
            self.assertEqual(got['marks'], {'enhance'}, rarity)
            self.assertNotIn('advice', got)
            self.assertEqual(i18n.t(got['hint'][0], **got['hint'][1]),
                             f'These values do not fit a level 85 {rarity} item at +0; check the enhancement and the values.')
        # giá trị không khớp ở mức cường hoá nào (Speed 40 quá 6 lần roll): nói tên chỉ số, viền đỏ đúng ô đó
        got = app.evaluate(item(enhance=0, main='hp', subs=[('spd', 40), ('cc', 4), ('atk_pct', 7), ('cd', 6)]), 60)
        self.assertEqual(got['hint'], ('hint_odd_stat', {'level': 85, 'rarity': 'Epic', 'enhance': 0, 'stat': 'Speed',
                                                         'value': '40'}))
        self.assertEqual(got['marks'], {'value0'})
        self.assertEqual(i18n.t(got['hint'][0], **got['hint'][1]), 'Speed 40 does not fit a level 85 Epic item at +0; check it.')
        # cấp 90 (không có ô Cường hoá để sửa): từng giá trị có thể có, cả bộ thiếu 5 lần nâng: viền đỏ ở mọi giá trị
        got = app.evaluate(item(level=90, main='hp', subs=[('spd', 5), ('cc', 4), ('atk_pct', 5), ('cd', 5)]), 60)
        self.assertEqual((got['hint'][0], got['marks']), ('hint_odd_reforged', {'value0', 'value1', 'value2', 'value3'}))
        self.assertNotIn('verdict', got)

    def test_other_enhancement_needs_same_substat_count(self):
        """Món Heroic thật ở +0 (3 chỉ số phụ) gõ nhầm Health % 4 thành 40: 40 cần 4 lần nâng, chỉ món +15 có, mà món Heroic
        +15 có 4 chỉ số phụ chứ không phải 3. Không mức cường hoá nào có 3 chỉ số phụ khớp, nên viền đỏ ở ô Health % (giá trị
        sai) chứ không ở Cường hoá, ở mọi mức từ +0 tới +11 (trước đây: ô Cường hoá, chọn mức nào cũng không hết đỏ)."""
        for subs in ([('hp_pct', 40), ('atk', 40), ('cd', 6)], [('spd', 20), ('cc', 4), ('cd', 6)]):
            for enhance in range(12):                                       # Heroic +0 tới +11: 3 chỉ số phụ
                got = app.evaluate(item(rarity='Heroic', enhance=enhance, main='hp', subs=subs), 60)
                self.assertEqual((got['hint'][0], got['marks']), ('hint_odd_stat', {'value0'}), (subs[0], enhance))
        got = app.evaluate(item(rarity='Heroic', main='hp', subs=[('hp_pct', 40), ('atk', 40), ('cd', 6)]), 60)
        self.assertEqual(i18n.t(got['hint'][0], **got['hint'][1]),
                         'Health % 40 does not fit a level 85 Heroic item at +0; check it.')

    def test_values_that_fit_no_enhancement(self):
        """Epic cấp 85 ở +15: Speed 16, Crit Chance 14, Crit Damage 22, Health % 13 cần ít nhất 9 lần nâng, món +15 chỉ có 5.
        Không mức cường hoá nào khớp, đổi Cường hoá không giúp gì: không viền đỏ ở Cường hoá ở bất kỳ mức nào. Ở +15 từng giá
        trị đều có thể có, nên viền đỏ ở mọi giá trị và dòng nhắc bảo kiểm tra các giá trị, không nhắc mức cường hoá."""
        subs = [('spd', 16), ('cc', 14), ('cd', 22), ('hp_pct', 13)]
        got = app.evaluate(item(enhance=15, subs=subs), 60)
        self.assertEqual((got['state'], got['odd']), ('ok', True))
        self.assertEqual(got['hint'], ('hint_odd_reforged', {'level': 85, 'rarity': 'Epic', 'enhance': 15}))
        self.assertEqual(got['marks'], {'value0', 'value1', 'value2', 'value3'})
        self.assertEqual(i18n.t(got['hint'][0], **got['hint'][1]), 'These values do not fit a level 85 Epic item; check them.')
        for key in ('verdict', 'final', 'reforged', 'sim', 'chance', 'advice'):
            self.assertNotIn(key, got)
        for enhance in range(score.MAX_ENHANCE + 1):                        # mọi mức: viền đỏ chỉ ở các ô giá trị
            marks = app.evaluate(item(enhance=enhance, subs=subs), 60)['marks']
            self.assertTrue(marks and all(m.startswith('value') for m in marks), (enhance, marks))

    def test_advice_follows_shown_percent(self):
        """Lời khuyên theo đúng số % đang hiện: 19.6% hiện '20%' nên là 'Tuỳ bạn', 49.52% hiện '50%' nên là 'Nên cường hoá
        tiếp', đúng 1000 trên 5000 là 20%."""
        subs = [('spd', 3), ('cc', 4), ('cd', 5), ('eff', 6)]
        for hits, total, shown, advice in ((196, 1000, '20%', score.MAYBE), (194, 1000, '19%', score.STOP),
                                           (1000, 5000, '20%', score.MAYBE), (2476, 5000, '50%', score.KEEP),
                                           (2474, 5000, '49%', score.MAYBE), (1, 1000, '<1%', score.STOP),
                                           (998, 1000, '>99%', score.KEEP)):
            sims = np.array([50.0] * (total - hits) + [80.0] * hits)
            with mock.patch.object(score, 'simulate', return_value=sims):
                got = app.evaluate(item(main='hp', subs=subs), 70)
            self.assertEqual((got['pct'], got['advice']), (shown, advice), (hits, total))


class Interface(unittest.TestCase):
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
            if self.a.calc_job:                 # lần tính còn chờ: huỷ, kẻo chạy sau khi cửa sổ đã đóng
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
        """Chờ lần tính lại sau khi gõ (DEBOUNCE)."""
        end = time.time() + 2
        while self.a.calc_job and time.time() < end:
            self.root.update()
            time.sleep(0.01)
        self.assertIsNone(self.a.calc_job)

    def test_type_an_item(self):
        a = self.a
        self.assertEqual(a.pill.cget('text'), '● Type an item')
        self.assertEqual((a.score_label.cget('text'), str(a.score_label.cget('style'))), ('Equipment Score —', 'ScoreMuted.TLabel'))
        self.type_item(subs=[('Speed', '4'), ('Critical Hit Chance', '5'), ('Critical Hit Damage', '6'), ('Attack %', '8')])
        self.assertEqual(a.score_label.cget('text'), 'Equipment Score —')  # chưa tính ngay: chờ gõ xong
        self.wait_calc()
        # 8 + 8 + 6.86 + 8 = 30.86, chỉ số chính Health 540 × 1.6 = 864 × 0.00928 = 8.02 -> 38
        self.assertEqual(a.score_label.cget('text'), 'Equipment Score 38')
        self.assertEqual(a.pill.cget('text'), '● Score 38')
        self.assertEqual(a.fribbels_label.cget('text'), 'Fribbels gear score: 31')
        self.assertEqual(a.main_value.cget('text'), '864')
        self.assertEqual(sorted(r['rolls'].cget('text') for r in a.rows), ['×1', '×1', '×1', '×2'])     # +3: một lần nâng
        self.assertEqual([r['unit'].cget('text') for r in a.rows], ['', '%', '%', '%'])
        self.assertEqual(a.plan_title.cget('text'), 'If you keep enhancing')
        self.assertRegex(a.line1.cget('text'), r'^At \+15 and reforged: usually \d+ \(from \d+ to \d+\)$')
        self.assertRegex(a.line2.cget('text'), r'^Chance to reach 85: ')
        self.assertIn(a.advice.cget('text'), ('Keep enhancing', 'Borderline', 'Stop here'))
        self.assertFalse(a.reforge_label.winfo_manager())
        # mục tiêu cao: khả năng thấp -> nên dừng
        a.target_var.set('200')
        self.wait_calc()
        self.assertEqual(a.line2.cget('text'), 'Chance to reach 200: 0%')
        self.assertEqual((a.advice.cget('text'), str(a.advice.cget('style'))), ('Stop here', 'Card.bad.Pill.TLabel'))
        a.target_var.set('')
        self.wait_calc()
        self.assertEqual(a.line2.cget('text'), 'Type a target score.')
        self.assertFalse(a.advice.winfo_manager())

    def test_main_value_is_computed(self):
        """Không có ô nhập giá trị chỉ số chính: tool tính theo cấp, chỉ số và mức cường hoá, hiện như game cạnh ô Chỉ số chính."""
        a = self.a
        self.assertEqual(a.main_value.cget('text'), '')                     # chưa chọn chỉ số chính
        self.type_item(level='88', enhance='+15', main='Attack %')
        self.wait_calc()
        self.assertEqual(a.main_value.cget('text'), '65%')
        self.type_item(level='85', enhance='+6', main='Speed')
        self.wait_calc()
        self.assertEqual(a.main_value.cget('text'), '17')                   # 8 × 2.2 = 17.6: game hiện 17
        a.main_box.set('')
        a.changed()
        self.wait_calc()
        self.assertEqual(a.main_value.cget('text'), '')

    def test_shown_percent_matches_advice(self):
        """'20%' luôn đi với 'Borderline', không bao giờ với 'Stop here', đúng như ghi chú dưới lời khuyên."""
        a = self.a
        sims = np.array([50.0] * 804 + [80.0] * 196)                         # 19.6%: hiện '20%'
        with mock.patch.object(score, 'simulate', return_value=sims):
            self.type_item(enhance='+0', subs=[('Speed', '3'), ('Critical Hit Chance', '4'), ('Critical Hit Damage', '5'),
                                               ('Effectiveness', '6')])
            a.target_var.set('70')
            self.wait_calc()
        self.assertEqual(a.line2.cget('text'), 'Chance to reach 70: 20%')
        self.assertEqual((a.advice.cget('text'), str(a.advice.cget('style'))), ('Borderline', 'Card.warn.Pill.TLabel'))
        self.assertIn('Borderline: 20 to 49%.', a.plan_note.cget('text'))
        self.assertIn('From 5,000 simulated enhancements', a.plan_note.cget('text'))

    def test_at_15_and_level_90(self):
        a = self.a
        self.type_item(enhance='+15', subs=[('Speed', '18'), ('Critical Hit Chance', '4'), ('Attack %', '7'),
                                            ('Critical Hit Damage', '6')])
        self.wait_calc()
        # 36 + 6.4 + 7 + 6.86 = 56.26, Health 2700 × 0.00928 = 25.06 -> 81; sau reforge: Speed 22, Crit Chance 5, Attack % 8,
        # Crit Damage 7 = 68, Health 2835 (cấp 90) = 26.31 -> 94
        self.assertEqual(a.score_label.cget('text'), 'Equipment Score 81')
        self.assertEqual(a.reforge_label.cget('text'), 'After reforge: 94')
        self.assertEqual(a.main_value.cget('text'), '2,700')
        self.assertEqual(a.rows[0]['rolls'].cget('text'), '×6')
        self.assertEqual(a.plan_title.cget('text'), 'Against your target')
        self.assertEqual(a.line1.cget('text'), 'Final score after reforge: 94 (target 85)')
        self.assertEqual(a.advice.cget('text'), 'Good')
        # 'Good': nhãn trung tính (nền viên thuốc của 'muted', chữ thường), không màu nhấn
        self.assertEqual((str(a.advice.cget('style')), str(a.pill.cget('style'))), ('Card.fg.Pill.TLabel', 'fg.Pill.TLabel'))
        self.assertEqual(a.style.lookup('Card.fg.Pill.TLabel', 'foreground'), app.PALETTES['light']['fg'])
        self.assertEqual(a.style.layout('fg.Pill.TLabel'), a.style.layout('muted.Pill.TLabel'))
        a.target_var.set('55')
        self.wait_calc()
        self.assertEqual(a.advice.cget('text'), 'Great')
        self.assertEqual(str(a.advice.cget('style')), 'Card.ok.Pill.TLabel')
        # cấp 90: ô Cường hoá khoá ở +15, không reforge nữa
        a.level_box.set('90')
        a.changed()
        self.assertEqual(a.enhance_box.get(), '+15')
        self.assertTrue(a.enhance_box.instate(['disabled']))
        self.wait_calc()
        self.assertFalse(a.reforge_label.winfo_manager())
        self.assertEqual(a.main_value.cget('text'), '2,835')
        self.assertEqual(a.hint.cget('text'), 'Level 90 items are reforged and already at +15.')
        a.rows[0]['var'].set('40')                                          # Speed 40 không thể có ở đồ cấp 90
        self.wait_calc()
        self.assertEqual(a.hint.cget('text'), 'Speed 40 does not fit a level 90 Epic item at +15; check it.')
        self.assertEqual(str(a.hint.cget('style')), 'CardWarn.TLabel')
        self.assertEqual(str(a.pill.cget('style')), 'warn.Pill.TLabel')
        self.assertEqual(str(a.rows[0]['entry'].cget('style')), 'Bad.TEntry')
        self.assertFalse(a.advice.winfo_manager())                          # không có 'Great' cho giá trị không thể có
        a.level_box.set('88')
        a.changed()
        self.assertFalse(a.enhance_box.instate(['disabled']))

    def test_impossible_values_in_the_window(self):
        a = self.a
        # Cường hoá còn ở +15 của món trước, món mới mới ở +0: không 'Great' / 'Good' / 'Weak', chỉ một dòng nhắc
        self.type_item(enhance='+15', subs=[('Speed', '4'), ('Critical Hit Chance', '4'), ('Critical Hit Damage', '5'),
                                            ('Effectiveness', '5')])
        a.target_var.set('20')
        self.wait_calc()
        self.assertEqual(a.hint.cget('text'),
                         'These values do not fit a level 85 Epic item at +15; check the enhancement and the values.')
        self.assertEqual(str(a.enhance_box.cget('style')), 'Bad.Card.TCombobox')
        self.assertEqual(a.score_label.cget('text'), 'Equipment Score 50')       # 25.11 + Health 2700: 25.06
        for widget in (a.advice, a.line1, a.line2, a.plan_note, a.reforge_label):
            self.assertFalse(widget.winfo_manager(), widget)
        self.assertEqual((a.check.cget('text'), str(a.check.cget('style'))), ('Check the values first.', 'CardBodyMuted.TLabel'))
        self.assertTrue(a.check.winfo_manager())
        self.assertEqual([r['rolls'].cget('text') for r in a.rows], [''] * 4)
        self.assertEqual(str(a.pill.cget('style')), 'warn.Pill.TLabel')
        # sửa mức cường hoá: hết viền đỏ, có lại khả năng và lời khuyên
        a.enhance_box.set('+0')
        a.changed()
        self.wait_calc()
        self.assertEqual(str(a.enhance_box.cget('style')), 'Card.TCombobox')
        self.assertFalse(a.check.winfo_manager())
        self.assertTrue(a.advice.winfo_manager())
        # một giá trị không thể có ở mức cường hoá nào: nói tên chỉ số và trang bị, viền đỏ đúng ô đó
        a.rows[0]['var'].set('40')
        self.wait_calc()
        self.assertEqual(a.hint.cget('text'), 'Speed 40 does not fit a level 85 Epic item at +0; check it.')
        self.assertEqual([str(r['entry'].cget('style')) for r in a.rows], ['Bad.TEntry', 'TEntry', 'TEntry', 'TEntry'])
        self.assertEqual(str(a.enhance_box.cget('style')), 'Card.TCombobox')
        self.assertFalse(a.advice.winfo_manager())
        a.set_language('vi')
        self.assertEqual(a.hint.cget('text'), 'Speed 40 không khớp với trang bị Epic cấp 85 ở +0; hãy kiểm tra lại.')
        self.assertEqual(a.check.cget('text'), 'Kiểm tra lại các chỉ số trước.')
        a.set_language('en')

    def test_finished_item_after_clear(self):
        """Sau Xoá, ô Cường hoá về +0; nhập một món đã cường hoá xong mà quên chọn mức cường hoá: viền đỏ ở ô Cường hoá, các
        giá trị đúng không bị tô đỏ (trước đây ngược lại: Speed 18 đúng bị tô đỏ). Chọn đúng +15 thì hết đỏ."""
        a = self.a
        finished = [('Speed', '18'), ('Critical Hit Chance', '4'), ('Attack %', '7'), ('Critical Hit Damage', '6')]
        self.type_item(enhance='+15', subs=finished)
        self.wait_calc()
        self.assertEqual((a.view['state'], a.view['odd']), ('ok', False))
        a.clear()
        self.assertEqual(a.enhance_box.get(), '+0')
        self.type_item(enhance=a.enhance_box.get(), subs=finished)          # món sau: quên chọn mức cường hoá, ô vẫn +0
        self.wait_calc()
        self.assertEqual(a.hint.cget('text'),
                         'These values do not fit a level 85 Epic item at +0; check the enhancement and the values.')
        self.assertEqual(str(a.enhance_box.cget('style')), 'Bad.Card.TCombobox')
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
        self.assertEqual(str(a.enhance_box.cget('style')), 'Card.TCombobox')
        self.assertEqual((a.view['odd'], a.reforge_label.cget('text')), (False, 'After reforge: 94'))
        self.assertTrue(a.advice.winfo_manager())

    def test_values_that_fit_no_enhancement_in_the_window(self):
        """Cả bộ cần 9 lần nâng, món +15 có 5: không mức cường hoá nào khớp, nên ô Cường hoá không viền đỏ; mọi giá trị có viền
        đỏ và dòng nhắc bảo kiểm tra các giá trị, ở cả hai ngôn ngữ. Sửa các giá trị gõ nhầm thì hết đỏ."""
        a = self.a
        self.type_item(enhance='+15', main='Attack %', subs=[('Speed', '16'), ('Critical Hit Chance', '14'),
                                                             ('Critical Hit Damage', '22'), ('Health %', '13')])
        self.wait_calc()
        self.assertEqual(a.hint.cget('text'), 'These values do not fit a level 85 Epic item; check them.')
        self.assertEqual(str(a.hint.cget('style')), 'CardWarn.TLabel')
        self.assertEqual(str(a.enhance_box.cget('style')), 'Card.TCombobox')
        self.assertEqual([str(r['entry'].cget('style')) for r in a.rows], ['Bad.TEntry'] * 4)
        self.assertEqual(a.check.cget('text'), 'Check the values first.')
        self.assertFalse(a.advice.winfo_manager())
        a.set_language('vi')
        self.assertEqual(a.hint.cget('text'), 'Các giá trị này không khớp với trang bị Epic cấp 85; hãy kiểm tra lại.')
        a.set_language('en')
        a.rows[1]['var'].set('4')                                           # Crit Chance 4, Crit Damage 6: đúng
        a.rows[2]['var'].set('6')
        self.wait_calc()
        self.assertEqual((a.view['state'], a.view['odd']), ('ok', False))
        self.assertEqual([str(r['entry'].cget('style')) for r in a.rows], ['TEntry'] * 4)
        self.assertEqual(str(a.enhance_box.cget('style')), 'Card.TCombobox')

    def test_big_numbers_in_game_style(self):
        """Điểm, trạng thái và ghi chú đánh giá ghi số như dòng nhắc (numfmt.number), ở cả hai ngôn ngữ: Health 1500 gõ nhầm
        vào dòng Speed cho 3,045 chứ không phải 3045; mục tiêu 999 thì 'Great' từ 1,009. Số dưới 1,000 không đổi."""
        a = self.a
        self.type_item(enhance='+15', subs=[('Speed', '1500'), ('Critical Hit Chance', '4'), ('Attack %', '7'),
                                            ('Critical Hit Damage', '6')])
        self.wait_calc()
        self.assertEqual(a.hint.cget('text'), 'Speed 1,500 does not fit a level 85 Epic item at +15; check it.')
        self.assertEqual((a.score_label.cget('text'), a.pill.cget('text')), ('Equipment Score 3,045', '● Score 3,045'))
        a.set_language('vi')
        self.assertEqual((a.score_label.cget('text'), a.pill.cget('text')), ('Điểm trang bị 3,045', '● Điểm 3,045'))
        a.set_language('en')
        a.rows[0]['var'].set('18')
        a.target_var.set('999')
        self.wait_calc()
        self.assertEqual(a.line1.cget('text'), 'Final score after reforge: 94 (target 999)')
        self.assertEqual(a.plan_note.cget('text'), 'Good: your target or more. Great: 1,009 or more. Weak: under your target.')
        a.set_language('vi')
        self.assertEqual(a.plan_note.cget('text'), 'Tốt: từ mục tiêu trở lên. Rất tốt: từ 1,009 trở lên. Yếu: dưới mục tiêu.')
        a.set_language('en')
        # điểm sau reforge và kết quả giả lập từ 1,000 trở lên (món thật không tới, chỉ để thử cách ghi số)
        with mock.patch.object(score, 'final_score', return_value=1234):
            a.target_var.set('998')
            self.wait_calc()
        self.assertEqual(a.reforge_label.cget('text'), 'After reforge: 1,234')
        self.assertEqual(a.line1.cget('text'), 'Final score after reforge: 1,234 (target 998)')
        with mock.patch.object(score, 'simulate', return_value=np.full(1000, 2345.0)):
            a.enhance_box.set('+12')
            a.changed()
            self.wait_calc()
        self.assertEqual(a.line1.cget('text'), 'At +15 and reforged: usually 2,345 (from 2,345 to 2,345)')
        self.assertEqual(a.line2.cget('text'), 'Chance to reach 998: 100%')

    def test_empty_score_card_keeps_score_line(self):
        """Chưa đủ chỉ số: thẻ Điểm vẫn có dòng điểm ở trên cùng ('—' chữ mờ), lời nhắc ở dưới; có điểm thì về Score.TLabel."""
        a = self.a
        self.assertEqual(a.score_label.winfo_manager(), 'pack')
        self.assertEqual((a.score_label.cget('text'), str(a.score_label.cget('style'))), ('Equipment Score —', 'ScoreMuted.TLabel'))
        self.assertEqual(a.style.lookup('ScoreMuted.TLabel', 'foreground'), app.PALETTES['light']['muted'])
        self.assertEqual(a.style.lookup('ScoreMuted.TLabel', 'font'), a.style.lookup('Score.TLabel', 'font'))
        self.assertEqual(a.empty.winfo_manager(), 'pack')
        slaves = a.empty.master.pack_slaves()                               # dòng điểm ở trên, lời nhắc ở dưới
        self.assertLess(slaves.index(a.score_label), slaves.index(a.empty))
        self.type_item(subs=[('Speed', '4'), ('Critical Hit Chance', '5'), ('Critical Hit Damage', '6'), ('Attack %', '8')])
        self.wait_calc()
        self.assertEqual(str(a.score_label.cget('style')), 'Score.TLabel')
        self.assertEqual(a.empty.winfo_manager(), '')
        a.clear()                                                           # trống lại: lại '—' chữ mờ
        self.assertEqual((a.score_label.cget('text'), str(a.score_label.cget('style'))), ('Equipment Score —', 'ScoreMuted.TLabel'))
        a.set_language('vi')
        self.assertEqual(a.score_label.cget('text'), 'Điểm trang bị —')

    def test_unset_boxes_are_muted(self):
        """Ô chưa chọn: dòng phụ hiện '—' (không phải '-'), ô chính trống; cả hai chữ mờ ('Unset.Card.TCombobox'), vẫn đọc là
        chưa chọn; chọn rồi thì về 'Card.TCombobox', sai thì vẫn viền đỏ."""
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
        a.rows[2]['box'].set('Health')                                      # trùng chỉ số chính: viền đỏ thắng chữ mờ
        a.changed()
        self.wait_calc()
        self.assertEqual(str(a.rows[2]['box'].cget('style')), 'Bad.Card.TCombobox')
        a.rows[2]['box'].set(app.NO_DATA)                                   # chọn lại '—': chưa chọn, chữ mờ
        a.changed()
        self.wait_calc()
        self.assertIsNone(a.read_item()['subs'][2]['stat'])
        self.assertEqual(str(a.rows[2]['box'].cget('style')), 'Unset.Card.TCombobox')
        a.toggle_theme()                                                    # nền tối: màu mờ của nền tối
        self.assertEqual(a.style.lookup('Unset.Card.TCombobox', 'foreground', ['readonly']), app.PALETTES['dark']['muted'])
        a.clear()
        self.assertEqual([str(b.cget('style')) for b in [a.main_box] + [r['box'] for r in a.rows]],
                         ['Unset.Card.TCombobox'] * 5)

    def test_clear_button_tip(self):
        """Nút Xoá có chú thích nói rõ xoá gì, giữ gì; đổi ngôn ngữ thì đổi chữ chú thích."""
        a = self.a
        self.assertEqual(a.clear_btn.cget('text'), 'Clear')
        self.assertIsInstance(a.clear_tip, app.Tip)
        self.assertIs(a.clear_tip.widget, a.clear_btn)
        self.assertEqual(a.clear_tip.text, 'Clear the main stat, substats and enhancement. Level and rarity stay.')
        a.set_language('vi')
        self.assertEqual(a.clear_tip.text, 'Xoá chỉ số chính, các dòng phụ và mức cường hoá. Cấp và độ hiếm giữ nguyên.')
        a.set_language('en')
        self.assertEqual(a.clear_tip.text, i18n.STRINGS['tip_clear']['en'])

    def test_wrong_input_is_marked(self):
        a = self.a
        self.type_item(main='Speed', subs=[('Speed', '4'), ('Critical Hit Chance', '4'), ('Critical Hit Damage', '5'),
                                           ('Effectiveness', '5')])
        self.wait_calc()
        self.assertEqual(a.empty.cget('text'), 'Check the values first.')    # không bảo "nhập chỉ số" khi đã nhập đủ
        self.assertEqual(a.pill.cget('text'), '● Check the values')
        self.assertEqual([str(b.cget('style')) for b in (a.main_box, a.rows[0]['box'], a.rows[1]['box'])],
                         ['Bad.Card.TCombobox', 'Bad.Card.TCombobox', 'Card.TCombobox'])
        a.main_box.set('Health')
        a.changed()
        self.wait_calc()
        self.assertEqual([str(b.cget('style')) for b in (a.main_box, a.rows[0]['box'])], ['Card.TCombobox'] * 2)
        self.assertEqual(a.view['state'], 'ok')
        # nhiều chỉ số phụ hơn độ hiếm cho phép: viền đỏ ở Độ hiếm và Cường hoá
        a.rarity_box.set('Rare')
        a.changed()
        self.wait_calc()
        self.assertEqual(a.hint.cget('text'), 'A Rare item at +3 has 2 substats.')
        self.assertEqual([str(b.cget('style')) for b in (a.rarity_box, a.enhance_box)], ['Bad.Card.TCombobox'] * 2)

    def test_only_plain_digits(self):
        """Ô giá trị và ô điểm mục tiêu không nhận '²', '①' (isdigit() nhận nhưng int() lỗi sau mỗi lần ngừng gõ)."""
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
        heights = [int(str(b.cget('height'))) for b in (a.enhance_box, a.main_box, a.rows[0]['box'], a.level_box)]
        self.assertEqual(heights, [6, 11, 12, 3])                     # +0, +3, … +15; 11 chỉ số, '—' + 11 chỉ số, 3 cấp
        self.assertEqual(list(a.enhance_box.cget('values')), ['+0', '+3', '+6', '+9', '+12', '+15'])

    def test_alone_shows_once_at_full_size(self):
        """Chạy riêng: cửa sổ ẩn trong lúc dựng và hiện một lần, đã đủ cỡ (không hiện thấp, rộng rồi mới giãn ra)."""
        root = tk.Tk()
        root.attributes('-alpha', 0.0)                                      # có hiện thì cũng không thấy
        try:
            states, shown = [], []
            root.deiconify = lambda: shown.append(root.minsize())           # không hiện thật: chỉ ghi lại lúc gọi
            real = app.dark_title_bar
            with mock.patch.object(app, 'dark_title_bar', lambda win, dark: (states.append(win.state()), real(win, dark))):
                b = app.App(root, settings=self.path)
            px = b.skin.px
            self.assertEqual(set(states), {'withdrawn'})                     # lúc vẽ thanh tiêu đề: chưa hiện
            self.assertEqual(shown, [(px(app.TOOL_SIZE[0]), px(app.TOOL_SIZE[1]))])
        finally:
            root.destroy()

    def test_vietnamese_and_theme(self):
        a = self.a
        self.type_item(subs=[('Speed', '4'), ('Critical Hit Chance', '5'), ('Critical Hit Damage', '6'), ('Attack %', '8')])
        self.wait_calc()
        a.set_language('vi')
        self.assertEqual(a.score_label.cget('text'), 'Điểm trang bị 38')
        self.assertEqual(a.fribbels_label.cget('text'), 'Gear score của Fribbels: 31')
        self.assertEqual(a.plan_title.cget('text'), 'Nếu cường hoá tiếp')
        self.assertRegex(a.line2.cget('text'), r'^Khả năng đạt 85: [<>]?\d+%$')     # không có dấu cách trước %
        self.assertIn(a.advice.cget('text'), ('Nên cường hoá tiếp', 'Tuỳ bạn', 'Nên dừng'))
        self.assertIn('Tính từ 5,000 lần', a.plan_note.cget('text'))         # số kiểu của game ở cả hai ngôn ngữ
        self.assertEqual(a.pill.cget('text'), '● Điểm 38')
        self.assertEqual(a.icons.tips['theme'].text, 'Chuyển sang nền tối')
        for widget, key, kw in a._texts:                                    # mọi chữ cố định đều đã đổi
            self.assertEqual(widget.cget('text'), i18n.t(key, **kw))
        a.toggle_theme()
        self.root.update()
        self.assertEqual(a.cfg['theme'], 'dark')
        self.assertEqual(a.icons.tips['theme'].text, 'Chuyển sang nền sáng')
        a.toggle_topmost()
        self.assertTrue(a.cfg['topmost'])
        self.assertEqual(str(a.icons.buttons['pin'].cget('style')), 'On.Icon.TButton')
        self.assertFalse(a.icons.buttons['sound'].winfo_manager())          # tool này chỉ có ghim và màu nền
        a.set_language('en')
        self.assertEqual(a.plan_title.cget('text'), 'If you keep enhancing')

    def test_settings_kept(self):
        a = self.a
        # Heroic ở +6 có 3 chỉ số phụ (cái thứ 4 đến ở +12)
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
        self.assertEqual(b.rarity_box.get(), 'Heroic')                      # Xoá giữ cấp và độ hiếm
        self.assertEqual(b.pill.cget('text'), '● Type an item')

    def test_bad_settings_file(self):
        with open(self.path, 'w', encoding='utf-8') as f:
            json.dump({'theme': 'pink', 'target_score': 'x', 'item': {'level': 70, 'subs': [{'stat': 'luck', 'value': -1}]}},
                      f)
        cfg = app.load_settings(self.path)
        self.assertEqual((cfg['theme'], cfg['target_score'], cfg['item']['level']), ('dark', 85, 85))
        self.assertEqual(len(cfg['item']['subs']), app.ROWS)
        self.assertEqual(cfg['item']['subs'][0], {'stat': None, 'value': None})
        # sửa tay: cấp 85.0 (số thực), màu nền / ngôn ngữ là list / dict: tool vẫn mở được, dùng giá trị mặc định
        with open(self.path, 'w', encoding='utf-8') as f:
            json.dump({'theme': [], 'language': {}, 'item': {'level': 85.0, 'enhance': 3.0}}, f)
        cfg = app.load_settings(self.path)
        self.assertEqual((cfg['theme'], cfg['language'], cfg['item']['level'], cfg['item']['enhance']), ('dark', None, 85, 0))
        self.assertIs(type(cfg['item']['level']), int)
        # mục tiêu cũ theo gear score của Fribbels ('target', thấp hơn ~25 điểm): không dùng; mức cường hoá lẻ về mốc ngay dưới
        with open(self.path, 'w', encoding='utf-8') as f:
            json.dump({'target': 60, 'item': {'enhance': 14}}, f)
        cfg = app.load_settings(self.path)
        self.assertEqual((cfg['target_score'], cfg['item']['enhance']), (85, 12))
        self.root.destroy()
        self.root = tk.Tk()
        self.root.withdraw()
        b = app.App(self.root, settings=self.path)
        self.assertEqual(b.level_box.get(), '85')
        os.remove(self.path)                                                # lần mở đầu: chưa có file
        self.assertEqual(app.load_settings(self.path), app.DEFAULTS)

    def test_strings_have_both_languages(self):
        fields = lambda text: {name for _, name, _, _ in string.Formatter().parse(text) if name}
        for key, text in i18n.STRINGS.items():
            self.assertEqual(set(text), set(i18n.LANGUAGES), key)
            self.assertEqual(fields(text['en']), fields(text['vi']), key)

    def test_numbers_in_game_style(self):
        """Số trên giao diện theo kiểu của game ở cả hai ngôn ngữ: 4.2%, 5,000; không có dấu cách trước %."""
        for key, text in i18n.STRINGS.items():
            for lang, s in text.items():
                self.assertNotRegex(s, r'\d\s+%', (key, lang))
                self.assertNotRegex(s, r'×\d+,\d', (key, lang))
        self.assertIn('Crit Chance ×1.6, Crit Damage ×1.14', i18n.STRINGS['footnote']['vi'])


def raised(message, depth=0):
    """(loại lỗi, lỗi, traceback) của một ValueError thật, sâu thêm `depth` lần gọi, như report_callback_exception nhận."""
    def fail(n):
        if n:
            fail(n - 1)
        raise ValueError(message)
    try:
        fail(depth)
    except ValueError as e:
        return type(e), e, e.__traceback__


class Report(unittest.TestCase):
    """Báo lỗi / Góp ý (shared/report.py, 08/12): một nút con bọ ở góc trên giữa GitHub và Ủng hộ (12/12, như bản Android),
    chú thích tiếng Anh / tiếng Việt, bấm thì mở menu Báo lỗi… / Góp ý…, mỗi mục mở cửa sổ báo lỗi của Gear Check; lời
    mời báo lỗi sau một lỗi bất ngờ chỉ một lần mỗi lần chạy; thông tin kỹ thuật và file báo lỗi; cửa sổ vẫn vừa cỡ cố
    định ở 100 % và 150 %. Dữ liệu, log, cài đặt và %LOCALAPPDATA% là thư mục tạm; trình duyệt (report.open_link, webbrowser.open), clipboard, Explorer và hộp thoại đều giả:
    không mở, không gửi, không hiện gì thật (cửa sổ báo lỗi gắn với cửa sổ gốc đã ẩn nên cũng ẩn)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, 'settings.json')
        self.boxes, self.answer = [], False
        # trình duyệt, clipboard, Explorer và hộp thoại hỏi: đồ giả chung (tests/fakes.py), ghi vào self.opened, self.copied,
        # self.browser, self.asked; hộp thoại hỏi trả về self.answer
        for p in (mock.patch.object(app, 'DATA', self.tmp.name),
                  mock.patch.object(app, 'LOGS', os.path.join(self.tmp.name, 'logs')),
                  mock.patch.object(app, 'REPORT_SETTINGS', os.path.join(self.tmp.name, 'report-settings.txt')),
                  mock.patch.object(app, 'last_error', ''),
                  mock.patch.dict(os.environ, {'LOCALAPPDATA': os.path.join(self.tmp.name, 'local')}),
                  *sandbox_report(self),
                  mock.patch.object(app.messagebox, 'showerror', lambda *a, **k: self.boxes.append(a))):
            p.start()
            self.addCleanup(p.stop)
        report._asked.clear()
        app.save_settings(dict(app.DEFAULTS, theme='light', language='en'), self.path)
        i18n.set_language('en')
        self.root = tk.Tk()
        self.root.withdraw()
        self.a = app.App(self.root, settings=self.path)

    def tearDown(self):
        for win in list(report._windows.values()):
            win.report.close()
        report._asked.clear()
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
        """Chữ chú thích sau khi rê chuột vào nút (rời chuột ngay: không mở cửa sổ chú thích)."""
        button = self.a.icons.buttons[key]
        button.event_generate('<Enter>')
        text = self.a.icons.link_tips[key].text
        button.event_generate('<Leave>')
        return text

    def pick(self, index):
        """Bấm nút Báo lỗi (con bọ) rồi chọn mục thứ index trong menu nhỏ của nút (0: Báo lỗi…, 1: Góp ý…). tk_popup giả: menu
        không hiện thật (trên Windows tk_popup chờ tới khi menu đóng)."""
        menus = []
        with mock.patch.object(tk.Menu, 'tk_popup', lambda menu, x, y, entry='': menus.append(menu)):
            self.a.icons.buttons['report'].invoke()
        self.assertEqual(len(menus), 1)
        menus[0].invoke(index)
        menus[0].destroy()

    def test_corner_buttons(self):
        """Ghim, màu nền | GitHub, Báo lỗi (con bọ), Ủng hộ: Góp ý gộp vào nút Báo lỗi như bản Android (12/12), không còn nút
        bong bóng thoại; chú thích theo ngôn ngữ đang dùng; bấm nút thì mở menu nhỏ Báo lỗi… / Góp ý… theo ngôn ngữ."""
        bar = self.a.icons
        shown = [next(k for k, w in bar.buttons.items() if w is s) for s in bar.frame.pack_slaves()]
        self.assertEqual(shown, ['pin', 'theme', 'github', 'report', 'sponsor'])
        self.assertEqual(bar.links, ['github', 'report', 'sponsor'])
        self.assertNotIn('feedback', bar.buttons)
        self.assertEqual(str(bar.buttons['report'].cget('image')[0]), 'skin_icon_bug')
        self.assertEqual(self.tip('report'), 'Report a problem or send feedback')
        calls = []
        bar.report = calls.append                                   # chỉ xem menu gọi gì, không mở cửa sổ báo lỗi
        for lang, labels in (('en', ['Report a problem…', 'Send feedback…']), ('vi', ['Báo lỗi…', 'Góp ý…'])):
            self.a.set_language(lang)
            with mock.patch.object(tk.Menu, 'tk_popup', lambda m, x, y, entry='': None):
                menu = bar.report_menu()
            self.assertEqual([menu.entrycget(i, 'label') for i in range(menu.index('end') + 1)], labels)
            menu.invoke(0)
            menu.invoke(1)
            menu.destroy()
        self.assertEqual(calls, ['bug', 'idea', 'bug', 'idea'])
        self.assertEqual(self.tip('report'), 'Báo lỗi hoặc góp ý')

    def test_buttons_open_the_report_window(self):
        """Chọn Báo lỗi… trong menu của nút con bọ: cửa sổ báo lỗi của Gear Check theo ngôn ngữ và màu của tool; thông tin kỹ
        thuật có điểm mục tiêu, độ hiếm, cấp và mức cường hoá; có phần file báo lỗi, không có ô tích ảnh. Tiếp tục trên
        GitHub: chép thông tin vào clipboard, mở form báo lỗi điền sẵn Gear Check. Chọn Góp ý…: cửa sổ góp ý thay cửa sổ cũ."""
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
        self.assertRegex(lines[0], r'^Arkysuite \d+\.\d+\.\d+ \((from source|installed)\) · Gear Check · language en$')
        self.assertEqual(lines[2:], ['Target score: 75', 'Item: Heroic, level 85, +6', 'Last error: none'])
        self.assertIn('attach', rw.widgets)
        self.assertNotIn('file_pictures', rw.widgets)               # Gear Check không có ảnh
        # form gửi trong app (20/12): không lời dẫn, ô thông tin kỹ thuật đóng sẵn tới khi bấm Xem ▸
        self.assertNotIn('intro', rw.widgets)
        self.assertEqual(rw.widgets['summary_label'].cget('text'), 'Summary')
        self.assertEqual(rw.widgets['details_box'].master.winfo_manager(), '')
        for w in (a.root, rw.win):                                  # nút chữ phải hiện rồi mới nhận cú bấm chuột giả
            w.attributes('-alpha', 0.0)                             # có hiện thì cũng không thấy
        a.root.deiconify()
        rw.win.update()
        rw.widgets['details_toggle'].event_generate('<Button-1>')
        self.assertEqual(rw.widgets['details_box'].master.winfo_manager(), 'pack')
        self.assertEqual(rw.widgets['details_toggle'].cget('text'), 'Hide ▾')
        rw.github()                                                 # Báo công khai trên GitHub: tạo file (luồng riêng), mở form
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
        a.target_var.set('')                                        # ô mục tiêu trống
        a.recalc()
        a.toggle_theme()
        self.pick(0)
        rw = report.window('gear-check').report
        self.assertEqual((rw.kind, rw.lang, rw.c), ('bug', 'vi', app.PALETTES['dark']))
        self.assertIn('\nTarget score: not set\n', rw.details)

    def test_unexpected_error_asks_once_per_session(self):
        """Lỗi bất ngờ: ghi vào logs/app_error.log như trước; lần đầu trong lần chạy hỏi có muốn báo lỗi không (tên tool, biểu
        tượng lỗi, lỗi trên một dòng), trả lời Không thì không mở gì; các lần sau chỉ hiện hộp báo lỗi cũ. Phần báo lỗi tự
        lỗi: vẫn hiện hộp báo lỗi cũ."""
        app.report_error(*raised('bad level', depth=4))
        self.assertEqual(self.asked, [('Gear Check', report.text('ask_error', 'en', error='ValueError: bad level'), 'error')])
        self.assertEqual(self.boxes, [])
        self.assertIsNone(report.window('gear-check'))
        # lỗi gần nhất cho báo lỗi: loại lỗi và lời nhắn, rồi 3 khung gọi cuối
        self.assertTrue(app.last_error.startswith('ValueError: bad level\n  File "'), app.last_error)
        self.assertEqual(app.last_error.count('  File "'), 3)
        self.assertEqual(self.a.ctx['last_error'](), app.last_error)
        app.report_error(*raised('second'))
        self.assertEqual(len(self.asked), 1)                        # chỉ hỏi một lần mỗi lần chạy
        self.assertEqual(self.boxes, [('Gear Check', "ValueError('second')\nDetails: logs/app_error.log")])
        with open(os.path.join(self.tmp.name, 'logs', 'app_error.log'), encoding='utf-8') as f:
            self.assertEqual(f.read().count('Traceback (most recent call last):'), 2)
        report._asked.clear()
        with mock.patch.object(report, 'ask_after_error', side_effect=tk.TclError('broken')):
            app.report_error(*raised('third'))
        self.assertEqual(len(self.boxes), 2)

    def test_yes_opens_the_report_with_the_error(self):
        """Trả lời Có: cửa sổ Báo lỗi (tiếng đang dùng) có lỗi vừa xảy ra, đường dẫn đã che; clipboard có thêm log cuối và toàn
        bộ lỗi gần nhất."""
        self.answer = True
        self.a.set_language('vi')
        app.report_error(*raised('bad level'))
        self.assertEqual(self.asked[0][1], report.text('ask_error', 'vi', error='ValueError: bad level'))
        rw = report.window('gear-check').report
        self.assertEqual((rw.kind, rw.lang), ('bug', 'vi'))
        self.assertIn('\nLast error: ValueError: bad level\n  File "', rw.details)
        self.assertNotIn(os.environ['USERPROFILE'], rw.details)
        rw.github()                                                 # Báo công khai trên GitHub: tạo file, mở form
        end = time.time() + 10
        while rw.file_job and time.time() < end:
            rw.win.update()
            time.sleep(0.02)
        self.assertTrue(self.opened[0].startswith(report.ISSUE_URL + '?template=bug.yml&title=%5BGear%20Check%5D%20&tool=Gear%20Check&'))
        self.assertIn('\nLast log lines:\n--- ', self.copied[0])     # phần cuối app_error.log
        self.assertIn('\nFull last error:\nValueError: bad level\n', self.copied[0])

    def test_report_file(self):
        """File báo lỗi: settings.txt (cài đặt đang dùng, món đồ đang xem từng dòng; chỉ đúng / sai, số và lựa chọn đã biết,
        chữ khác thành <text>) và logs/app_error.log đã che đường dẫn. ctx['make_file'] chạy ở luồng riêng (không đụng tới
        Tk); không có ảnh."""
        a = self.a
        a.main_box.set('Health')
        a.rows[0]['box'].set('Speed')
        a.rows[0]['var'].set('4')
        a.target_var.set('')
        a.recalc()
        a.cfg['language'] = 'Nguyễn'                                 # chữ lạ (vd. từ biến môi trường của cửa sổ chung)
        got = {}
        worker = threading.Thread(target=lambda: got.update(files=a.ctx['make_file'](True)))
        worker.start()
        worker.join(10)
        self.assertEqual(got.get('files'), [('settings.txt', app.REPORT_SETTINGS, True)])     # chưa có lỗi: chưa có log
        with open(app.REPORT_SETTINGS, encoding='utf-8') as f:
            self.assertEqual(f.read().split('\n'),
                             ['theme: light', 'topmost: false', 'language: <text>', 'target: none', 'level: 85',
                              'rarity: Epic', 'enhance: 0', 'main: hp', 'sub1_stat: spd', 'sub1_value: 4']
                             + [f'sub{i}_{part}: none' for i in range(2, 5) for part in ('stat', 'value')] + [''])
        a.cfg['language'] = 'en'
        app.log_error('Traceback (most recent call last):\n  File "' + os.path.join(os.environ['USERPROFILE'], 'x.py')
                      + '", line 1\nValueError: x')
        path = report.make_zip(a.ctx, False)
        self.assertEqual(os.path.dirname(path), os.path.join(self.tmp.name, 'reports'))
        self.assertRegex(os.path.basename(path), r'^Arkysuite-gear-check-report-\d{8}-\d{6}\.zip$')
        with zipfile.ZipFile(path) as z:
            self.assertEqual(sorted(z.namelist()), ['details.txt', 'logs/app_error.log', 'settings.txt'])
            log, details = (z.read(name).decode('utf-8') for name in ('logs/app_error.log', 'details.txt'))
        self.assertEqual(log.splitlines()[1:], ['Traceback (most recent call last):', '  File "%USERPROFILE%\\x.py", line 1',
                                                'ValueError: x'])
        self.assertNotIn(os.environ['USERPROFILE'], log + details)
        self.assertIn('\nLast log lines:\n--- ', details)

    def test_window_fits_at_100_and_150_percent(self):
        """Nút Báo lỗi không làm cửa sổ rộng hơn cỡ cố định của mọi tool (TOOL_SIZE) ở tỉ lệ 100 % và 150 %: dòng trên cùng
        (chữ trạng thái dài nhất của cả hai ngôn ngữ, khoảng trống, 5 nút góc) vừa trong khung chính."""
        for scaling, scale in ((96 / 72, 1.0), (2.0, 1.5)):        # tk scaling: điểm ảnh mỗi point (96 dpi, 144 dpi)
            root = tk.Tk()
            root.withdraw()
            root.tk.call('tk', 'scaling', scaling)
            try:
                b = app.App(root, settings=self.path)
                px = b.skin.px
                self.assertAlmostEqual(b.skin.scale, scale, places=2)
                self.assertEqual(len(b.icons.frame.pack_slaves()), 5)
                room = px(app.TOOL_SIZE[0]) - px(app.MARGIN[0]) - px(app.MARGIN[2])     # lề cửa sổ hai bên
                for lang in i18n.LANGUAGES:
                    b.set_language(lang)
                    for color, text in (('muted', i18n.t('st_enter')), ('warn', i18n.t('st_check')),
                                        ('accent', i18n.t('st_score', score=numfmt.number(3020)))):
                        b.show_status(color, text)
                        root.update_idletasks()
                        what = (scale, lang, text)
                        self.assertLessEqual(b.pill.winfo_reqwidth() + px(24) + b.icons.frame.winfo_reqwidth(), room, what)
                        self.assertLessEqual(root.winfo_reqwidth(), px(app.TOOL_SIZE[0]), what)
            finally:
                root.destroy()


class Docs(unittest.TestCase):
    def test_readmes_quote_the_app(self):
        """README tiếng Anh và tiếng Việt: trích đúng chữ của app, đúng lúc thêm chỉ số phụ, có đánh dấu bản 1.4.0 (tool và
        nút Báo lỗi / Góp ý ở góc trên). Thành ngữ: tests/run_tests.py ở gốc repo (DocsTest.test_no_idioms)."""
        folder, texts = os.path.dirname(HERE), {}
        for lang, name in (('en', 'README.md'), ('vi', os.path.join('docs', 'README.vi.md'))):
            with open(os.path.join(folder, name), encoding='utf-8') as f:
                texts[lang] = ' '.join(f.read().split())                     # bỏ xuống dòng giữa câu
        has = lambda lang, part: self.assertTrue(part in texts[lang], f'{lang}: thiếu {part!r}')    # lỗi không in cả README
        try:
            for lang in texts:
                i18n.set_language(lang)
                for key in ('card_item', 'card_score', 'sec_future', 'lbl_target', 'lbl_rolls', 'btn_clear', 'adv_keep',
                            'adv_maybe', 'adv_stop', 'verdict_great', 'verdict_good', 'verdict_weak', 'check_first',
                            'lbl_enhance'):         # viền đỏ ở ô Cường hoá khi các giá trị khớp một mức khác
                    has(lang, f'*{i18n.t(key)}*')
                has(lang, '*{}*'.format(i18n.t('hint_odd_stat', stat='Speed', value='40', level=85, rarity='Epic', enhance=15)))
                for key in ('tip_report', 'menu_report', 'menu_feedback'):     # nút con bọ: chú thích và hai mục menu
                    has(lang, f'*{support.text(key, lang)}*')
        finally:
            i18n.set_language('en')
        # Giữ số phiên bản ra mắt Gear Check khi Arkysuite đổi cách đánh số.
        self.assertEqual(texts['en'].count('(introduced in 1.4.0)'), 1)
        self.assertEqual(texts['vi'].count('(ra mắt ở bản 1.4.0)'), 1)
        # một nút con bọ mở menu Báo lỗi… / Góp ý… (12/12), không còn nút bong bóng thoại
        has('en', 'The bug button in the top right corner, *Report a problem or send feedback*, opens a menu with '
                  '*Report a problem…* and *Send feedback…*')
        has('vi', 'Nút hình con bọ ở góc trên bên phải, *Báo lỗi hoặc góp ý*, mở một menu có *Báo lỗi…* và *Góp ý…*')
        self.assertNotIn('speech bubble', texts['en'])
        self.assertNotIn('bong bóng chat', texts['vi'])
        # gửi trong app (20/12, SPEC_FEEDBACK.md): cửa sổ nhỏ có nút Gửi (tới thẳng tác giả), liên kết báo công khai trên GitHub;
        # trang báo lỗi / form gửi riêng (Tally) đã bỏ
        has('en', 'they open a small window where you write and press **Send** (it goes straight to the developer, not public), '
                  'or use the link to report publicly on GitHub.')
        has('vi', 'chúng mở một cửa sổ nhỏ để bạn viết rồi bấm **Gửi** (đi thẳng tới tác giả, không công khai), hoặc dùng liên '
                  'kết để báo công khai trên GitHub.')
        has('en', 'Nothing is sent until you press **Send**.')
        has('vi', 'Chưa có gì được gửi cho tới khi bạn bấm **Gửi**.')
        for lang, text in texts.items():
            for old in ('the report page', 'trang báo lỗi', 'send privately', 'gửi riêng', 'coming soon', 'sắp có'):
                self.assertNotIn(old, text, lang)
        # chỉ số phụ còn thiếu đến ở các lần roll cuối (score.expected_subs)
        has('en', 'a Heroic item its 4th substat at +12, a Rare item its 3rd at +9 and its 4th at +12')
        has('vi', 'đồ Heroic có chỉ số phụ thứ 4 ở +12, đồ Rare có chỉ số thứ 3 ở +9 và thứ 4 ở +12')
        # viền đỏ khi không mức cường hoá nào khớp: ở các giá trị (app.evaluate)
        has('en', 'When they fit no enhancement at all, the red border is on the values.')
        has('vi', 'Khi chúng không khớp với mức cường hoá nào, viền đỏ nằm ở các giá trị.')
        # điểm như Equipment Score của game: mục tiêu mặc định, các mốc cường hoá, hệ số trong bảng đúng như score.py
        target = app.DEFAULTS['target_score']
        has('en', f'**Target score** ({target} by default)')
        has('vi', f'**Điểm mục tiêu** (mặc định {target})')
        has('en', 'The enhancement list has only +0, +3, +6, +9, +12 and +15')
        has('vi', 'Ô cường hoá chỉ có +0, +3, +6, +9, +12 và +15')
        for lang, sep in (('en', '.'), ('vi', ',')):
            for stat, name in (('atk', 'Attack'), ('hp', 'Health'), ('spd', 'Speed')):
                has(lang, f'| {name} | {str(score.MAIN_WEIGHTS[stat]).replace(".", sep)} |')
            has(lang, f'| Speed | {score.SUB_WEIGHTS["spd"]} |')
            has(lang, '| 0{}095 |'.format(sep))                                   # Attack cố định
            self.assertNotIn('The main stat does not count', texts[lang])
            self.assertNotIn('Chỉ số chính không được tính', texts[lang])


if __name__ == '__main__':
    unittest.main(verbosity=1)
