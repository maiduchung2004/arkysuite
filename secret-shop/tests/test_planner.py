"""Kiểm tra Kế hoạch triệu hồi (planner.py): tỉ lệ từ lịch sử, phép tính, mô phỏng, chữ hai ngôn ngữ, giao diện (Tk ẩn,
2 ngôn ngữ). Chạy riêng: secret-shop\\.venv\\Scripts\\python.exe secret-shop\\tests\\test_planner.py; cũng nằm trong
run_tests.py (main()). Không đụng game / giả lập / adb; lịch sử luôn ở thư mục tạm, không đọc dữ liệu thật của người dùng."""
import ast
import os
import re
import shutil
import string
import sys
import tempfile
import time
import tkinter as tk
import traceback
import unittest
from tkinter import font as tkfont, ttk

TOOL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHARED = os.path.join(os.path.dirname(TOOL), 'shared')
sys.path.insert(0, TOOL)
if SHARED not in sys.path:
    sys.path.append(SHARED)         # numfmt, hub_link, ui_style: như dòng sys.path của app.py
import i18n         # noqa: E402
import numfmt       # noqa: E402
import planner      # noqa: E402
from hub_link import TOOL_SIZE  # noqa: E402
from planner import (BOOKMARKS_PER_PULL, CAP, COVENANT_ITEM, FRIENDSHIP_GOLD, LIMITED_GUARANTEE_PULLS,  # noqa: E402
                     MEDALS_PER_PULL, MYSTIC_GUARANTEE_PULLS, MYSTIC_ITEM, PRIOR_REFRESHES, REFRESH_SKYSTONE,
                     TYPICAL_RATES)

HEADER_VI = 'Bắt đầu,Thời gian (phút),Refresh,Skystone đã tiêu,Vàng đã tiêu,Covenant,Mystic,Friendship,Lý do dừng'
AUTHOR_ROW = '2026-11-14,1.0,1883,5649,0,79,14,904,x'       # lịch sử của tác giả (07/12): 1,883 lần refresh
NONE_TICKED = {'covenant': False, 'mystic': False, 'friendship': False}
NB = '\u00a0'       # dấu cách không ngắt dòng trong planner.STRINGS ('tỉ lệ', 'K / M / B')


def write(folder, name, lines, encoding='utf-8-sig'):
    with open(os.path.join(folder, name), 'w', encoding=encoding, newline='') as f:
        f.write('\r\n'.join(lines) + '\r\n')


def style_like_app(root):
    """Style như app.apply_theme (ảnh bo góc của Skin, phông chữ, lề nút / ô nhập, màu cảnh báo) để đo bề ngang và màu
    giống trong tool. Trả về Skin (px theo độ phóng màn hình thật của máy chạy test)."""
    from ui_style import FONT, PALETTES, Skin
    s = ttk.Style(root)
    s.theme_use('clam')
    skin = Skin(root, s)
    c = PALETTES['light']
    skin.apply(c)
    s.configure('.', font=(FONT, 9))
    s.configure('Section.TLabel', font=(FONT + ' Semibold', 9))
    s.configure('CardValue.TLabel', font=(FONT + ' Semibold', 14))
    s.configure('TButton', padding=(8, 2), width=0)
    s.configure('TEntry', padding=(4, 1))
    s.configure('warn.Pill.TLabel', foreground=c['warn'])
    return skin


class HistoryTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_rates_from_history_with_pending(self):
        write(self.dir, 'history.csv', [
            HEADER_VI,
            '2026-11-14 20:56:26,1.0,200,600,1000000,3,1,7,Đã đủ 200 lần refresh.',
            '2026-11-15 10:00:00,2.0,100,300,500000,2,0,2,"Dừng, theo người dùng"',
            '2026-11-15 11:00:00,1.0,50,150,0,1,0,Đã dừng',          # file cũ 8 cột (chưa có Friendship)
            'dòng hỏng',
        ])
        write(self.dir, 'history_pending.csv', [HEADER_VI, '2026-11-16 09:00:00,1.0,150,450,0,4,2,0,Xong'])
        counts = planner.history_counts(self.dir)
        self.assertEqual(counts, {'refreshes': 500, 'covenant': 10, 'mystic': 3, 'friendship': 9,
                                  'friendship_refreshes': 450})   # dòng 8 cột không tính cho Friendship
        rates = planner.rates_used(counts)
        k = PRIOR_REFRESHES
        self.assertAlmostEqual(rates['covenant'], (10 + k * TYPICAL_RATES['covenant']) / (500 + k))
        self.assertAlmostEqual(rates['mystic'], (3 + k * TYPICAL_RATES['mystic']) / (500 + k))
        self.assertAlmostEqual(rates['friendship'], (9 + k * TYPICAL_RATES['friendship']) / (450 + k))

    def test_ansi_file_still_read(self):
        with open(os.path.join(self.dir, 'history.csv'), 'wb') as f:
            f.write(b'B\xe9t \xe9\xe2u,x,Refresh,a,b,Covenant,Mystic,Friendship,r\r\n'
                    b'2026-11-14,1.0,400,1200,0,8,2,0,L\xfd do\r\n')
        self.assertEqual(planner.history_counts(self.dir), {'refreshes': 400, 'covenant': 8, 'mystic': 2,
                                                            'friendship': 0, 'friendship_refreshes': 400})

    def test_odd_cells_do_not_break_counts(self):
        # số khổng lồ / inf do sửa tay bằng Excel: không làm hỏng phép tính
        write(self.dir, 'history.csv', [HEADER_VI, '2026-11-14,1.0,inf,0,0,1e400,nan,9' + '9' * 400 + ',x'])
        counts = planner.history_counts(self.dir)
        self.assertEqual(counts['refreshes'], 0)
        self.assertLessEqual(counts['friendship'], planner.MAX_AMOUNT)
        planner.rates_used(counts)

    def test_no_history_uses_typical_rates(self):
        rates = planner.rates_used(planner.history_counts(os.path.join(self.dir, 'missing')))
        self.assertEqual(rates['refreshes'], 0)
        for item, typical in TYPICAL_RATES.items():
            self.assertAlmostEqual(rates[item], typical)

    def test_typical_rates_from_sources(self):
        # planner-4: epic7db (71 / 271 Skystone mỗi lần mua -> 4.2% / 1.1%), Friendship 48% (904 / 1,883)
        self.assertEqual(TYPICAL_RATES, {'covenant': 0.042, 'mystic': 0.011, 'friendship': 0.48})
        self.assertAlmostEqual(TYPICAL_RATES['covenant'], REFRESH_SKYSTONE / 71, places=3)
        self.assertAlmostEqual(TYPICAL_RATES['mystic'], REFRESH_SKYSTONE / 271, places=3)

    def test_history_blends_with_typical_rates(self):
        """planner-3: lịch sử chỉ kéo tỉ lệ thường gặp đi (ngắn ít, dài nhiều), không thay hẳn ở một ngưỡng: mua thêm
        một Mystic trong 300 lần refresh không làm kế hoạch Mystic dài gấp đôi."""
        def mystic_plan(bought, refreshes=300):
            rates = planner.rates_used({'refreshes': refreshes, 'covenant': 13, 'mystic': bought})
            return planner.plan({}, {'mystic': MYSTIC_GUARANTEE_PULLS * MEDALS_PER_PULL}, rates)['refresh_median']
        none, one, four = mystic_plan(0), mystic_plan(1), mystic_plan(4)
        self.assertLess(abs(one - none) / none, 0.1, (none, one))
        self.assertLess(abs(four - none) / none, 0.25, (none, four))
        short = planner.rates_used({'refreshes': 100, 'mystic': 0})['mystic']
        long = planner.rates_used({'refreshes': 20_000, 'mystic': 0})['mystic']
        self.assertGreater(short, 0.9 * TYPICAL_RATES['mystic'])    # 100 lần refresh không mua được: gần như không đổi
        self.assertLess(long, 0.2 * TYPICAL_RATES['mystic'])        # 20,000 lần không mua được: thấp hẳn
        self.assertGreater(long, 0)                                 # nhưng không bao giờ 0 ("không bao giờ ra")

    def test_author_history_rates(self):
        rates = planner.rates_used({'refreshes': 1883, 'covenant': 79, 'mystic': 14, 'friendship': 904})
        self.assertEqual((numfmt.rate(rates['covenant']), numfmt.rate(rates['mystic']),
                          numfmt.rate(rates['friendship'])), ('4.2%', '0.93%', '48%'))

    def test_default_dir_mirrors_app(self):
        if os.environ.get('LOCALAPPDATA'):
            self.assertEqual(planner.default_history_dir(),
                             os.path.join(os.environ['LOCALAPPDATA'], 'E7SecretShop', 'logs'))


class MathTest(unittest.TestCase):
    RATES = {'covenant': 0.012, 'mystic': 0.004}

    def test_needed_and_buys(self):
        self.assertEqual(planner.needed(100, 600), 500)
        self.assertEqual(planner.needed(700, 600), 0)
        self.assertEqual(planner.buys_needed(500, 5), 100)
        self.assertEqual(planner.buys_needed(501, 5), 101)
        self.assertEqual(planner.buys_needed(1, 50), 1)
        self.assertEqual(planner.buys_needed(0, 50), 0)

    def test_guarantee_presets(self):
        # planner-7: banner giới hạn chắc chắn ra ở lượt 121, banner Mystic ở lượt 201
        self.assertEqual(LIMITED_GUARANTEE_PULLS * BOOKMARKS_PER_PULL, 605)
        self.assertEqual(MYSTIC_GUARANTEE_PULLS * MEDALS_PER_PULL, 10_050)

    def test_gold(self):
        r = planner.plan({'covenant': 0, 'mystic': 0, 'gold': 10_000_000}, {'covenant': 600, 'mystic': 100}, self.RATES)
        self.assertEqual((r['cov_buys'], r['mys_buys'], r['fr_buys']), (120, 2, 0))
        self.assertEqual(r['gold'], 120 * COVENANT_ITEM[1] + 2 * MYSTIC_ITEM[1])
        self.assertEqual(r['gold_short'], r['gold'] - 10_000_000)

    def test_gold_counts_friendship_buys(self):
        """planner-5: bot mua cả Friendship (chọn sẵn) trong những lần refresh đó: 25M vàng không đủ cho bảo đảm banner
        giới hạn khi có Friendship."""
        have, want = {'gold': 25_000_000}, {'covenant': 605}
        alone = planner.plan(have, want, TYPICAL_RATES)
        self.assertEqual(alone['gold_short'], 0)
        r = planner.plan(have, want, TYPICAL_RATES, friendship=True)
        fr = round(TYPICAL_RATES['friendship'] * r['refresh_median'])
        self.assertEqual(r['fr_buys'], fr)
        self.assertEqual(r['gold'], 121 * COVENANT_ITEM[1] + fr * FRIENDSHIP_GOLD)
        self.assertGreater(r['gold_short'], 0)
        r = planner.plan(have, {'covenant': 10 ** 9}, TYPICAL_RATES, friendship=True)     # không có số lần refresh
        self.assertEqual((r['status'], r['fr_buys']), ('beyond', None))

    def test_friendship_gold_uses_at_least_the_typical_rate(self):
        """Lịch sử chỉ ghi số lần mua: 5,000 lần refresh bỏ tích Friendship (0 lần mua) kéo tỉ lệ Friendship theo lịch sử
        xuống 13.71%. Nay tích Friendship thì bot mua theo tỉ lệ thật: vàng ước tính dùng tỉ lệ lớn hơn (ở đây tỉ lệ thường
        gặp 48%), nên bảo đảm banner giới hạn với 35M vàng là thiếu vàng (trước đây: khoảng 395 lần mua Friendship, 29.37M,
        'đủ vàng', mà bot cần khoảng 47M). Lịch sử có Friendship cao hơn tỉ lệ thường gặp thì dùng tỉ lệ theo lịch sử."""
        have, want = {'gold': 35_000_000}, {'covenant': LIMITED_GUARANTEE_PULLS * BOOKMARKS_PER_PULL}
        low = planner.rates_used({'refreshes': 5_000, 'covenant': 210, 'mystic': 55, 'friendship': 0})
        self.assertEqual(numfmt.rate(low['friendship']), '13.71%')
        r = planner.plan(have, want, low, friendship=True)
        fr = round(TYPICAL_RATES['friendship'] * r['refresh_median'])
        self.assertEqual(r['fr_buys'], fr)
        self.assertEqual(r['gold'], 121 * COVENANT_ITEM[1] + fr * FRIENDSHIP_GOLD)
        self.assertGreater(r['gold_short'], 0)
        high = planner.rates_used({'refreshes': 5_000, 'covenant': 210, 'mystic': 55, 'friendship': 3_000})
        self.assertGreater(high['friendship'], TYPICAL_RATES['friendship'])
        r = planner.plan(have, want, high, friendship=True)
        self.assertEqual(r['fr_buys'], round(high['friendship'] * r['refresh_median']))

    def test_simulation_deterministic(self):
        a = planner.simulate(50, 3, 0.012, 0.004, seed=5)
        b = planner.simulate(50, 3, 0.012, 0.004, seed=5)
        self.assertTrue((a == b).all())
        r1 = planner.plan({}, {'covenant': 600, 'mystic': 500}, self.RATES)
        r2 = planner.plan({}, {'covenant': 600, 'mystic': 500}, self.RATES)
        self.assertEqual(r1, r2)

    def test_single_goal_median_near_expectation(self):
        for want, item, per in (({'covenant': 600}, 'covenant', 5), ({'mystic': 1000}, 'mystic', 50)):
            r = planner.plan({}, want, self.RATES)
            expected = (want[item] / per) / self.RATES[item]
            self.assertLess(abs(r['refresh_median'] - expected) / expected, 0.05, (item, r, expected))
            self.assertGreaterEqual(r['refresh_p90'], r['refresh_median'])
            self.assertEqual(r['skystone_median'], r['refresh_median'] * REFRESH_SKYSTONE)

    def test_both_goals_share_refreshes(self):
        cov = planner.plan({}, {'covenant': 600}, self.RATES)['refresh_median']
        mys = planner.plan({}, {'mystic': 1000}, self.RATES)['refresh_median']
        both = planner.plan({}, {'covenant': 600, 'mystic': 1000}, self.RATES)['refresh_median']
        self.assertGreaterEqual(both, max(cov, mys))
        self.assertLess(both, cov + mys)        # cùng những lần refresh, không cộng dồn

    def test_adding_a_goal_never_lowers_the_estimate(self):
        """planner-8: Mystic cần nhiều lần refresh hơn; thêm mục tiêu Covenant không được ra ít lần refresh hơn (mỗi món
        một dãy số ngẫu nhiên riêng: từng lần thử của Mystic giữ nguyên)."""
        for mystic, covenant in ((10_050, 605), (10_000, 600), (500, 50), (2_500, 50)):
            alone = planner.plan({}, {'mystic': mystic}, TYPICAL_RATES)
            both = planner.plan({}, {'mystic': mystic, 'covenant': covenant}, TYPICAL_RATES)
            self.assertGreaterEqual(both['refresh_median'], alone['refresh_median'], (mystic, covenant))
            self.assertGreaterEqual(both['refresh_p90'], alone['refresh_p90'], (mystic, covenant))
        runs_alone = planner.simulate(0, 201, TYPICAL_RATES['covenant'], TYPICAL_RATES['mystic'])
        runs_both = planner.simulate(121, 201, TYPICAL_RATES['covenant'], TYPICAL_RATES['mystic'])
        self.assertTrue((runs_both >= runs_alone).all())

    def test_skystone_chance(self):
        r = planner.plan({'skystone': 0}, {'covenant': 600}, self.RATES)
        self.assertEqual((r['sky_chance'], numfmt.percent(r['sky_chance'])), (0.0, '0%'))    # chắc chắn thiếu
        r = planner.plan({'skystone': 10 ** 7}, {'covenant': 600}, self.RATES)
        self.assertEqual(numfmt.percent(r['sky_chance']), '>99%')      # mô phỏng không bao giờ ghi 100%
        r = planner.plan({}, {'covenant': 600}, self.RATES)
        r = planner.plan({'skystone': r['skystone_median']}, {'covenant': 600}, self.RATES)
        self.assertTrue(0.45 <= r['sky_chance'] <= 0.55, r['sky_chance'])

    def test_goal_met_and_empty(self):
        r = planner.plan({'covenant': 700, 'mystic': 60}, {'covenant': 600, 'mystic': 50}, self.RATES)
        self.assertEqual((r['status'], r['refresh_median'], r['gold']), ('done', 0, 0))
        self.assertEqual(planner.plan({'covenant': 5}, {}, self.RATES)['status'], 'empty')

    def test_zero_rate(self):
        r = planner.plan({}, {'covenant': 50, 'mystic': 50}, {'covenant': 0.01, 'mystic': 0.0})
        self.assertEqual((r['status'], r['impossible']), ('impossible', 'mystic'))
        self.assertIsNone(planner.simulate(1, 0, 0.0, 0.5))
        r = planner.plan({}, {'covenant': 50}, {'covenant': 0.01, 'mystic': 0.0})   # món tỉ lệ 0 không cần: vẫn tính
        self.assertEqual(r['status'], 'ok')

    def test_huge_goal(self):
        r = planner.plan({}, {'covenant': 10 ** 12}, self.RATES)
        self.assertEqual(r['status'], 'beyond')
        # trung vị 210,000 (> trần, < 2 x trần): phải mô phỏng rồi mới biết là quá trần
        r = planner.plan({}, {'covenant': int(CAP * 1.05 * 0.012) * 5}, self.RATES)
        self.assertEqual((r['status'], r['refresh_median'], r['sky_chance']), ('beyond', None, None))
        r = planner.plan({}, {'covenant': int(CAP * 0.95 * 0.012) * 5}, self.RATES)
        self.assertEqual(r['status'], 'ok')
        self.assertLessEqual(r['refresh_median'], CAP)

    def test_beyond_never_claims_enough_skystone(self):
        """planner-15: mục tiêu vượt trần không bao giờ ghi 'đủ Skystone trong 100% trường hợp'."""
        r = planner.plan({'skystone': 600_000}, {'covenant': 10_000_000}, self.RATES)
        self.assertEqual((r['status'], r['sky_chance']), ('beyond', None))

    def test_p90_beyond_the_cap(self):
        r = planner.plan({}, {'mystic': 39_000}, self.RATES)     # trung vị ~195,000, 9/10 trường hợp > 200,000
        self.assertEqual(r['status'], 'ok')
        self.assertLessEqual(r['refresh_median'], CAP)
        self.assertIsNone(r['refresh_p90'])

    def test_speed(self):
        # mô phỏng thật (kỳ vọng 83,333 lần refresh < 2 x trần), không phải lối thoát sớm 'beyond'
        start = time.perf_counter()
        r = planner.plan({}, {'covenant': 5_000, 'mystic': 10_000}, self.RATES)
        elapsed = time.perf_counter() - start
        self.assertEqual(r['status'], 'ok')
        self.assertGreater(r['refresh_median'], 80_000)
        self.assertLess(elapsed, 0.1)

    def test_parse_and_format(self):
        self.assertEqual(planner.parse_amount(''), 0)
        self.assertEqual(planner.parse_amount('1,000'), 1000)
        self.assertEqual(planner.parse_amount('25M'), 25_000_000)
        self.assertEqual(planner.parse_amount('1.5k'), 1500)
        self.assertIsNone(planner.parse_amount('1,00'))
        self.assertIsNone(planner.parse_amount('25M', units=False))          # K / M / B chỉ ở ô vàng
        self.assertEqual(planner.parse_amount('10000000000'), planner.MAX_AMOUNT)
        self.assertIsNone(planner.parse_amount('10000000001'))                # quá MAX_AMOUNT
        self.assertIsNone(planner.parse_amount('1' * (planner.MAX_CHARS + 1)))  # quá MAX_CHARS ký tự
        self.assertIsNone(planner.parse_amount('9' * 5000))                   # không đổi chuỗi khổng lồ ra số
        self.assertIsNone(planner.parse_amount('99999B'))
        for n in (0, 35_382, planner.MAX_AMOUNT - 1, planner.MAX_AMOUNT):    # chữ trong ô đọc lại ra đúng số
            self.assertEqual(planner.parse_amount(planner.amount_text(n)), n)
        self.assertEqual(planner.amount_text(35_382), '35,382')
        self.assertEqual(planner.fmt_gold(22_080_000), '22.08M')
        self.assertEqual(planner.fmt_gold(184_000), '184K')
        self.assertEqual(planner.fmt_gold(900), '900')

    def test_hint_maximum_is_accepted(self):
        """Chữ nhắc ô sai ghi 'tối đa 10,000,000,000' (numfmt.number(MAX_AMOUNT), 14 ký tự): gõ đúng như vậy thì ô nhận,
        lớn hơn một thì không; số lớn nhất đã lưu cũng hiện đúng như chữ nhắc."""
        shown = numfmt.number(planner.MAX_AMOUNT)
        self.assertEqual(shown, '10,000,000,000')
        for units in (True, False):                     # ô vàng và các ô khác
            self.assertEqual(planner.parse_amount(shown, units=units), planner.MAX_AMOUNT)
            self.assertIsNone(planner.parse_amount(numfmt.number(planner.MAX_AMOUNT + 1), units=units))
        self.assertEqual(planner.amount_text(planner.MAX_AMOUNT), shown)


class StringsTest(unittest.TestCase):
    """Chữ của planner (planner.STRINGS, ngoài i18n.py nên test_i18n không xét): đủ 2 ngôn ngữ, tham số khớp, mọi khoá
    dùng trong code đều có, số / phần trăm một kiểu (không dấu cách trước %), không còn chữ cũ, không chữ viết cứng."""
    FMT = string.Formatter()

    def fields(self, text):
        return sorted({f for _, f, _, _ in self.FMT.parse(text) if f})

    def test_languages_and_fields(self):
        for key, texts in planner.STRINGS.items():
            self.assertEqual(set(texts), set(i18n.LANGUAGES), key)
            self.assertEqual(self.fields(texts['en']), self.fields(texts['vi']), key)
            for lang, text in texts.items():
                text.format(**{f: '1,234' for f in self.fields(text)})
                self.assertNotIn(' %', text, (key, lang))

    def test_no_luck_wording(self):
        # planner-2: tỉ lệ là tỉ lệ thường gặp điều chỉnh theo lịch sử, không phải "độ may" của người chơi
        for texts in planner.STRINGS.values():
            for text in texts.values():
                self.assertNotRegex(text, r'(?i)luck|độ may|pity')

    def used_keys(self, path, names):
        keys = set()
        tree = ast.parse(open(path, encoding='utf-8').read())
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            fn = getattr(node.func, 'id', None) or getattr(node.func, 'attr', None)
            if fn not in names:
                continue
            arg = node.args[1] if fn == '_tr' else node.args[0]
            for value in ((arg.body, arg.orelse) if isinstance(arg, ast.IfExp) else (arg,)):
                if isinstance(value, ast.Constant) and isinstance(value.value, str):
                    keys.add(value.value)
        return keys

    def test_used_keys_exist(self):
        used = self.used_keys(planner.__file__, ('pt', '_tr'))
        used |= self.used_keys(os.path.join(TOOL, 'app.py'), ('pt',))       # app.py: planner.pt('tab_planner')
        self.assertIn('rates_history_one', used)
        self.assertFalse(used - set(planner.STRINGS), sorted(used - set(planner.STRINGS)))
        self.assertIn('box_items', i18n.STRINGS)            # tên mục Vật phẩm cần mua trong cảnh báo

    def test_no_hard_coded_text(self):
        tree = ast.parse(open(planner.__file__, encoding='utf-8').read())
        inside = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and any(getattr(t, 'id', '') == 'STRINGS' for t in node.targets):
                inside |= {id(n) for n in ast.walk(node.value)}
            if (isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and node.body
                    and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)):
                inside.add(id(node.body[0].value))
        found = [node.lineno for node in ast.walk(tree)
                 if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in inside
                 and any(ord(c) > 127 for c in node.value) and node.value != ' · ']
        self.assertFalse(found, found)


class UiTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        write(self.dir, 'history.csv', [HEADER_VI, '2026-11-14,1.0,1000,3000,0,40,8,0,x'])
        self.root = tk.Tk()
        self.root.withdraw()
        # lỗi trong callback của Tk (trace của biến, after, nút, sự kiện) bị tkinter bắt rồi chỉ in ra qua
        # report_callback_exception, test không thấy: gom lại, cuối mỗi test (tearDown) phải không có lỗi nào
        self.callback_errors = []
        self.root.report_callback_exception = lambda *e: self.callback_errors.append(e)
        self.lang = i18n.get_language()

    def tearDown(self):
        i18n.set_language(self.lang)
        self.root.destroy()
        shutil.rmtree(self.dir, ignore_errors=True)
        self.assertEqual([''.join(traceback.format_exception(*e)) for e in self.callback_errors], [])

    def build(self, settings=None, ticked=None, px=None):
        tab = planner.PlannerTab(self.root, px or (lambda n: n), i18n.t, self.dir, settings or {}, ticked=ticked)
        tab.pack(fill='both', expand=True)
        self.root.update_idletasks()
        return tab

    def type_and_wait(self, tab, values):
        for key, text in values.items():
            tab.vars[key].set(text)
        self.assertIsNotNone(tab._job)          # chưa tính ngay (chờ gõ xong)
        self.wait(tab)

    def wait(self, tab):
        deadline = time.time() + 2
        while tab._job and time.time() < deadline:
            self.root.update()
            time.sleep(0.01)
        self.assertIsNone(tab._job)

    def rates_line(self, n, covenant=40, mystic=8):
        rates = planner.rates_used({'refreshes': n, 'covenant': covenant, 'mystic': mystic})
        return numfmt.rate(rates['covenant']), numfmt.rate(rates['mystic'])

    def test_english(self):
        i18n.set_language('en')
        tab = self.build()
        self.assertIn('Enter what you want', tab.big.cget('text'))
        c, m = self.rates_line(1000)
        self.assertEqual(tab.lines['rates'].cget('text'), f'Rates used: Covenant {c}, Mystic {m} per refresh '
                                                          '(typical rates adjusted by the 1,000 refreshes in your history)')
        self.type_and_wait(tab, {'covenant_owned': '100', 'covenant_wanted': '600', 'skystone_owned': '30,000',
                                 'gold_owned': '25M'})
        text = tab.big.cget('text')
        self.assertRegex(text, r'^About [\d,]+ refreshes$')
        n = int(text.split()[1].replace(',', ''))
        expected = 100 / tab.rates['covenant']
        self.assertLess(abs(n - expected) / expected, 0.05)
        self.assertEqual(tab.lines['sky_enough'].cget('text'), 'Enough Skystone in >99% of cases')
        self.assertRegex(tab.lines['gold'].cget('text'),
                         r'^Gold: [\d.]+M for 100 Covenant \+ 0 Mystic \+ about [\d,]+ Friendship buys · ')
        self.assertEqual(tab.values()['gold_owned'], 25_000_000)
        self.assertEqual(tab.pull_labels['covenant_wanted'].cget('text'), '= 120 pulls')
        self.assertEqual(tab.preset_buttons['preset_limited'].cget('text'), 'Limited guarantee (121 pulls)')
        self.assertEqual(tab.preset_buttons['preset_mystic'].cget('text'), 'Mystic guarantee (201 pulls)')
        tab.preset_buttons['preset_limited'].invoke()
        self.assertEqual(tab.vars['covenant_wanted'].get(), '605')
        self.assertEqual(tab.pull_labels['covenant_wanted'].cget('text'), '= 121 pulls')
        tab.preset_buttons['preset_mystic'].invoke()
        self.assertEqual(tab.vars['mystic_wanted'].get(), '10,050')
        self.assertEqual(tab.pull_labels['mystic_wanted'].cget('text'), '= 201 pulls')
        tab.apply_preset('mystic_wanted', 50)
        self.assertEqual(tab.pull_labels['mystic_wanted'].cget('text'), '= 1 pull')

    def test_rows_name_the_unit(self):
        # planner-9: hàng ghi đúng tên vật phẩm (như ô Vật phẩm cần mua), không chỉ 'Covenant' / 'Mystic'
        i18n.set_language('vi')
        tab = self.build()
        texts = {w.cget('text') for w in tab.winfo_children()[0].winfo_children()[1].winfo_children()
                 if isinstance(w, ttk.Label)}
        self.assertTrue({'Covenant Bookmarks', 'Mystic Medals', 'Skystone', 'Vàng'} <= texts, texts)
        self.assertFalse({'Covenant', 'Mystic'} & texts)
        self.type_and_wait(tab, {'covenant_wanted': '600'})
        self.assertEqual(tab.pull_labels['covenant_wanted'].cget('text'), '= 120 lượt')
        self.assertEqual(tab.preset_buttons['preset_limited'].cget('text'), 'Chắc chắn ra tướng giới hạn (121 lượt)')
        self.assertEqual(tab.preset_buttons['preset_mystic'].cget('text'), 'Chắc chắn ra tướng Mystic (201 lượt)')
        i18n.set_language('en')
        tab.retranslate()               # chữ số lượt dựng lại theo ngôn ngữ mới
        self.assertEqual(tab.pull_labels['covenant_wanted'].cget('text'), '= 120 pulls')

    def test_vietnamese_and_retranslate(self):
        i18n.set_language('vi')
        tab = self.build({'covenant_wanted': 600, 'mystic_owned': 'x'})
        self.assertRegex(tab.big.cget('text'), r'^Khoảng [\d,]+ lần refresh$')
        self.assertEqual(tab.vars['covenant_wanted'].get(), '600')
        self.assertEqual(tab.vars['mystic_owned'].get(), '')       # giá trị sai kiểu trong settings bị bỏ
        self.assertRegex(tab.lines['sky_enough'].cget('text'), r'^Đủ Skystone trong (<1|\d+|>99)% trường hợp$')
        c, m = self.rates_line(1000)
        self.assertEqual(tab.lines['rates'].cget('text'),
                         f'Tỉ{NB}lệ dùng để tính: Covenant {c}, Mystic {m} mỗi lần refresh (tỉ{NB}lệ thường gặp, điều '
                         'chỉnh theo 1,000 lần refresh trong lịch sử của bạn)')
        i18n.set_language('en')
        tab.retranslate()
        self.assertRegex(tab.big.cget('text'), r'^About [\d,]+ refreshes$')
        self.assertTrue(tab.lines['rates'].cget('text').startswith('Rates used: '))
        self.assertEqual(planner.pt('tab_planner'), 'Summon Planner')

    def test_typical_rates_line(self):
        i18n.set_language('en')
        shutil.rmtree(self.dir)
        os.makedirs(self.dir)
        tab = self.build()
        self.assertEqual(tab.lines['rates'].cget('text'),
                         'Rates used: Covenant 4.2%, Mystic 1.1% per refresh (typical rates)')
        i18n.set_language('vi')
        tab.retranslate()
        self.assertEqual(tab.lines['rates'].cget('text'),
                         f'Tỉ{NB}lệ dùng để tính: Covenant 4.2%, Mystic 1.1% mỗi lần refresh (tỉ{NB}lệ thường gặp)')
        write(self.dir, 'history.csv', [HEADER_VI, '2026-11-14,1.0,1,3,0,0,0,0,x'])
        i18n.set_language('en')
        tab.reload_history()
        self.assertTrue(tab.lines['rates'].cget('text').endswith('(typical rates adjusted by the 1 refresh in your '
                                                                 'history)'))

    def test_author_history_line(self):
        # chữ quyết định cho dòng tỉ lệ (lịch sử 1,883 lần refresh của tác giả)
        write(self.dir, 'history.csv', [HEADER_VI, AUTHOR_ROW])
        i18n.set_language('en')
        tab = self.build()
        self.assertEqual(tab.lines['rates'].cget('text'), 'Rates used: Covenant 4.2%, Mystic 0.93% per refresh '
                                                          '(typical rates adjusted by the 1,883 refreshes in your history)')
        i18n.set_language('vi')
        tab.retranslate()
        self.assertEqual(tab.lines['rates'].cget('text'),
                         f'Tỉ{NB}lệ dùng để tính: Covenant 4.2%, Mystic 0.93% mỗi lần refresh (tỉ{NB}lệ thường gặp, điều '
                         'chỉnh theo 1,883 lần refresh trong lịch sử của bạn)')

    def test_bad_input_marks_the_field(self):
        """planner-13: ô sai viền đỏ (Bad.TEntry), sửa thì hết đỏ ngay; chữ K / M / B chỉ gõ được ở ô vàng."""
        i18n.set_language('en')
        tab = self.build()
        sky = tab.entries['skystone_owned']
        sky.insert(0, '10k')                    # ô Skystone chặn chữ khi gõ / dán
        self.assertEqual(tab.vars['skystone_owned'].get(), '')
        tab.entries['gold_owned'].insert(0, '25M')
        self.assertEqual(tab.vars['gold_owned'].get(), '25M')
        self.type_and_wait(tab, {'skystone_owned': '1,00', 'covenant_wanted': '600'})
        self.assertEqual(tab.big.cget('text'), 'Check the numbers')
        self.assertEqual(tab.lines['p90'].cget('text'),
                         f'Digits only, up to 10,000,000,000; Gold also takes K{NB}/{NB}M{NB}/{NB}B, for example 25M.')
        self.assertEqual(str(sky.cget('style')), 'Bad.TEntry')
        self.assertEqual(str(tab.entries['gold_owned'].cget('style')), 'TEntry')
        tab.vars['skystone_owned'].set('100')
        self.assertEqual(str(sky.cget('style')), 'TEntry')       # sửa ô -> hết đỏ ngay, chưa cần chờ tính lại
        self.wait(tab)
        self.assertRegex(tab.big.cget('text'), r'^About [\d,]+ refreshes$')

    def test_fields_belong_to_the_tab_window(self):
        """Biến của ô nhập thuộc cửa sổ Tk chứa tab, không phải cửa sổ Tk mặc định của tkinter. Trong run_tests.py,
        test_ux / test_admin / test_app_ui để lại một cửa sổ Tk thừa, không bị đóng, làm cửa sổ mặc định (tk.Toplevel()
        không có master tự tạo nó, game.destroy() không đóng nó): trước đây gõ vào ô không tới tab.vars, đặt tab.vars không
        hiện trong ô (test_bad_input_marks_the_field lỗi khi chạy cả bộ)."""
        other = tk.Tk()                 # cửa sổ Tk mặc định khác cửa sổ chứa tab, như cửa sổ bị để lại
        other.withdraw()
        other.report_callback_exception = self.root.report_callback_exception     # lỗi callback ở đây cũng gom
        self.addCleanup(other.destroy)
        real = tk._default_root
        tk._default_root = other
        try:
            i18n.set_language('en')
            tab = self.build()
        finally:
            tk._default_root = real
        tab.entries['gold_owned'].insert(0, '25M')
        self.assertEqual(tab.vars['gold_owned'].get(), '25M')              # gõ vào ô -> tới biến của tab
        tab.vars['covenant_wanted'].set('600')
        self.assertEqual(tab.entries['covenant_wanted'].get(), '600')      # đặt biến -> hiện trong ô
        self.wait(tab)
        self.assertRegex(tab.big.cget('text'), r'^About [\d,]+ refreshes$')

    def test_huge_numbers_never_crash(self):
        """planner-6: giữ phím số trong ô Muốn có (hàng trăm chữ số) không làm hỏng tab, không bị lưu, và số khổng lồ
        đã lưu trong settings.json bị bỏ khi mở tool (trước đây: OverflowError lúc mở, Secret Shop không mở được)."""
        i18n.set_language('en')
        tab = self.build({'covenant_wanted': 10 ** 400, 'mystic_wanted': 10 ** 10 + 1, 'gold_owned': 10 ** 10,
                          'skystone_owned': -5, 'unknown_key': 3})
        self.assertEqual(tab.vars['covenant_wanted'].get(), '')
        self.assertEqual(tab.vars['mystic_wanted'].get(), '')
        self.assertEqual(tab.vars['gold_owned'].get(), '10,000,000,000')    # đúng MAX_AMOUNT: giữ, đọc lại hợp lệ
        self.assertEqual(tab.vars['skystone_owned'].get(), '')
        self.assertNotIn('unknown_key', tab.values())
        self.assertNotEqual(tab.big.cget('text'), 'Check the numbers')
        for digits in (309, 5000):
            self.type_and_wait(tab, {'covenant_wanted': '9' * digits})
            self.assertEqual(tab.big.cget('text'), 'Check the numbers')
            self.assertEqual(str(tab.entries['covenant_wanted'].cget('style')), 'Bad.TEntry')
            self.assertEqual(tab.values()['covenant_wanted'], 0)    # values() không lỗi, giữ số hợp lệ trước đó
        self.type_and_wait(tab, {'covenant_wanted': '9,999,999,999'})      # lớn nhưng hợp lệ: quá trần, không lỗi
        self.assertEqual(tab.big.cget('text'), 'More than 200,000 refreshes')
        self.assertEqual(tab.lines['sky_enough'].cget('text'), '')         # planner-15: không phán đủ Skystone

    def test_absurd_numbers_do_not_raise(self):
        """planner-6: số lớn hơn MAX_AMOUNT (10**400 đã lưu trong settings.json, hàng trăm chữ số gõ vào ô) không bao giờ
        tới plan(), nơi số như vậy làm tràn số float (OverflowError), và không có lỗi nào (cả lỗi trong callback của Tk sau
        mỗi lần gõ: setUp gom lại, tearDown kiểm); số lớn nhất được nhận (MAX_AMOUNT, gõ đúng như chữ nhắc) ở mọi ô Muốn
        có + vàng + Skystone, có chọn Friendship, tới plan() mà không lỗi: quá trần."""
        real, largest = planner.plan, []

        def spy(have, want, *a, **k):           # số lớn nhất mỗi lần tới plan()
            largest.append(max([0, *have.values(), *want.values()]))
            return real(have, want, *a, **k)
        planner.plan = spy
        try:
            i18n.set_language('en')
            tab = self.build({'covenant_wanted': 10 ** 400, 'mystic_wanted': 10 ** 400, 'gold_owned': 10 ** 400})
            for text in ('9' * 400, '9' * 309, numfmt.number(planner.MAX_AMOUNT + 1)):
                self.type_and_wait(tab, {'mystic_wanted': text})
                self.assertEqual(tab.big.cget('text'), 'Check the numbers')
            shown = numfmt.number(planner.MAX_AMOUNT)
            for wanted in (('covenant_wanted',), ('mystic_wanted',), ('covenant_wanted', 'mystic_wanted')):
                values = dict.fromkeys(tab.vars, '')
                values.update(dict.fromkeys(wanted + ('gold_owned', 'skystone_owned'), shown))
                self.type_and_wait(tab, values)
                self.assertEqual(tab.big.cget('text'), 'More than 200,000 refreshes', wanted)
        finally:
            planner.plan = real
        self.assertEqual(max(largest), planner.MAX_AMOUNT)

    def test_plan_failure_shows_check_the_numbers(self):
        i18n.set_language('en')
        tab = self.build()
        real = planner.plan

        def broken(*a, **k):
            raise OverflowError('test')
        planner.plan = broken
        try:
            self.type_and_wait(tab, {'covenant_wanted': '600'})
        finally:
            planner.plan = real
        self.assertEqual(tab.big.cget('text'), 'Check the numbers')

    def test_callback_errors_are_caught(self):
        """Lỗi trong callback của Tk ngoài plan() (ở đây: lúc tính lại sau khi gõ) không còn lọt qua: setUp gom lại,
        tearDown báo lỗi. Test này cố ý gây một lỗi, rồi xoá nó khỏi danh sách."""
        i18n.set_language('en')
        tab = self.build()
        tab.show_pulls = lambda nums: 1 / 0
        self.type_and_wait(tab, {'covenant_wanted': '600'})
        self.assertEqual([e[0] for e in self.callback_errors], [ZeroDivisionError])
        self.callback_errors.clear()

    def test_p90_beyond_wording(self):
        """planner-16: trung vị dưới trần mà 9/10 trường hợp vượt trần: 'Để chắc 9/10: hơn ...', không nói 9/10 trường hợp
        cần hơn trần."""
        tab = self.build()
        tab.rates = dict(planner.rates_used({'refreshes': 0}), mystic=0.004)
        for lang, line in (('en', 'To be 90% sure: more than 200,000 refreshes'),
                           ('vi', 'Để chắc 9/10: hơn 200,000 lần refresh')):
            i18n.set_language(lang)
            tab.apply_preset('mystic_wanted', 39_000)
            self.assertEqual(tab.lines['p90'].cget('text'), line)
        self.assertEqual(tab.lines['sky'].cget('text')[-len('hơn 600,000 để chắc 9/10)'):], 'hơn 600,000 để chắc 9/10)')

    def test_unticked_items_and_friendship(self):
        """planner-5: món muốn có mà chưa chọn ở mục Vật phẩm cần mua -> cảnh báo nêu tên món và tên mục; vàng tính cả
        Friendship khi Friendship được chọn; app gọi schedule() khi ô tích đổi."""
        ticks = {'covenant': False, 'mystic': True, 'friendship': True}
        i18n.set_language('en')
        tab = self.build({'covenant_wanted': 605, 'gold_owned': 25_000_000}, ticked=lambda: dict(ticks))
        warn = tab.lines['warn']
        self.assertEqual(warn.cget('text'), 'Not selected under Items to buy: Covenant Bookmarks. '
                                            'The tool buys only selected items.')
        self.assertTrue(warn.winfo_manager())
        gold = tab.lines['gold'].cget('text')
        self.assertIn('Friendship buys', gold)
        self.assertIn('short of', gold)
        i18n.set_language('vi')
        tab.retranslate()
        self.assertEqual(warn.cget('text'), 'Chưa chọn ở mục Vật phẩm cần mua: Covenant Bookmarks. '
                                            'Tool chỉ mua các món đã chọn.')
        ticks.update(covenant=True, friendship=False)
        tab.schedule()
        self.wait(tab)
        self.assertEqual(warn.cget('text'), '')
        self.assertFalse(warn.winfo_manager())          # ẩn hẳn, không để dòng trống
        self.assertNotIn('Friendship', tab.lines['gold'].cget('text'))
        self.assertTrue(tab.lines['gold'].cget('text').endswith('đủ vàng'))
        ticks.update(friendship=True)
        tab.apply_preset('covenant_wanted', 10 ** 9)    # quá trần + Friendship: không phán đủ / thiếu vàng
        self.assertTrue(tab.lines['gold'].cget('text').endswith('chưa tính Friendship'))

    def test_friendship_history_does_not_hide_a_gold_shortfall(self):
        """Lịch sử 5,000 lần refresh bỏ tích Friendship (0 lần mua): nay tích Friendship, bảo đảm banner giới hạn, 35M vàng
        -> dòng vàng báo thiếu vàng (vàng Friendship theo tỉ lệ thường gặp 48%), không báo 'đủ vàng' như trước."""
        write(self.dir, 'history.csv', [HEADER_VI, '2026-11-14,60.0,5000,15000,0,210,55,0,x'])
        i18n.set_language('en')
        tab = self.build({'gold_owned': 35_000_000})
        self.assertEqual(numfmt.rate(tab.rates['friendship']), '13.71%')
        tab.preset_buttons['preset_limited'].invoke()
        r = tab.result
        self.assertEqual(r['fr_buys'], round(TYPICAL_RATES['friendship'] * r['refresh_median']))
        self.assertEqual(tab.lines['gold'].cget('text'),
                         f'Gold: {planner.fmt_gold(r["gold"])} for 121 Covenant + 0 Mystic + about '
                         f'{numfmt.number(r["fr_buys"])} Friendship buys · short of '
                         f'{planner.fmt_gold(r["gold"] - 35_000_000)} gold')

    def test_warning_colour_follows_theme(self):
        i18n.set_language('en')
        style = ttk.Style(self.root)
        style.theme_use('clam')
        style.configure('warn.Pill.TLabel', foreground='#8c4a00')
        tab = self.build({'mystic_wanted': 50}, ticked=lambda: NONE_TICKED)
        self.assertEqual(str(tab.lines['warn'].cget('foreground')), '#8c4a00')
        style.theme_use('clam')                 # như app.apply_theme khi đổi nền Sáng / Tối
        style.configure('warn.Pill.TLabel', foreground='#ffb766')
        self.root.update()
        self.assertEqual(str(tab.lines['warn'].cget('foreground')), '#ffb766')

    def test_cards_padded_from_pane_border(self):
        # planner-14: lề quanh hai thẻ (cả bốn phía), thẻ không dính viền khung notebook. Cửa sổ ẩn chưa đặt vị trí con
        # nên đo theo cỡ xin: 2 cột bằng nhau (khoảng giữa hai thẻ chia đôi cho hai cột) + lề trái phải; thẻ cao nhất + lề
        # trên dưới. Khoảng giữa chỉ tính một lần (trước đây cả khoảng nằm ở cột trái: cột uniform tính nó hai lần, tab
        # rộng thêm một PAD, cửa sổ chỉ còn dư 2 px ở 100%) và hai thẻ rộng bằng nhau
        tab = self.build()
        self.root.update_idletasks()
        left, right = tab.grid_slaves(row=0, column=0)[0], tab.grid_slaves(row=0, column=1)[0]
        half = planner.PAD // 2
        column = max(left.winfo_reqwidth() + half, right.winfo_reqwidth() + planner.PAD - half)
        self.assertEqual(tab.winfo_reqwidth(), 2 * column + 2 * planner.PAD)
        self.assertEqual(tab.winfo_reqheight(), max(left.winfo_reqheight(), right.winfo_reqheight()) + 2 * planner.PAD)
        tab.pack_forget()       # cửa sổ ẩn: đặt tab (place) đúng cỡ xin thì hai thẻ mới có bề ngang thật
        tab.place(x=0, y=0, width=tab.winfo_reqwidth(), height=tab.winfo_reqheight())
        self.root.update_idletasks()
        self.assertEqual(left.winfo_width(), right.winfo_width())
        self.assertEqual((left.winfo_x(), right.winfo_x() - left.winfo_x() - left.winfo_width(),
                          tab.winfo_width() - right.winfo_x() - right.winfo_width()), (planner.PAD,) * 3)

    def test_pull_count_fits_one_line(self):
        """'= 1,000 pulls' (5,000 bookmark / 50,000 medal) cạnh ô Muốn có vừa một dòng, không xuống dòng làm hàng cao lên
        (PULLS_W 64 thì xuống dòng: chữ rộng khoảng 66 px với phông của app)."""
        skin = style_like_app(self.root)
        i18n.set_language('en')
        tab = self.build(px=skin.px)
        for field, one, thousand in (('covenant_wanted', 5, 5_000), ('mystic_wanted', 50, 50_000)):
            label = tab.pull_labels[field]
            tab.apply_preset(field, one)
            self.root.update_idletasks()
            height = label.winfo_reqheight()            # '= 1 pull': một dòng
            tab.apply_preset(field, thousand)
            self.root.update_idletasks()
            self.assertEqual(label.cget('text'), '= 1,000 pulls')
            self.assertEqual(label.winfo_reqheight(), height, field)

    def test_boxes_stay_put_while_typing(self):
        """Chữ '= 120 pulls' hiện ra / dài ra cạnh ô Muốn có không đẩy các ô nhập sang ngang (ảnh chụp: ô Đang có dịch từ
        x=534 sang x=477 khi chữ hiện ra): cột của chữ giữ sẵn chỗ cho chữ rộng nhất ngay từ đầu, ở mọi số lượt (tới số
        lớn nhất ô nhận) và cả hai ngôn ngữ. Cửa sổ ẩn không tự cho tab bề ngang thật, nên đặt tab (place) đúng bề ngang
        phần của nó trong cửa sổ cỡ TOOL_SIZE, như test_width_fits_tool_size."""
        skin = style_like_app(self.root)
        share = skin.px(TOOL_SIZE[0] - 2 * 14 - 272 - (2 * 14 + 2) - 2)
        i18n.set_language('en')
        tab = planner.PlannerTab(self.root, skin.px, i18n.t, self.dir, {})
        tab.place(x=0, y=0, width=share, height=skin.px(TOOL_SIZE[1]))

        def boxes():
            self.root.update_idletasks()
            return {key: entry.winfo_rootx() for key, entry in tab.entries.items()}
        empty = boxes()
        for lang in ('en', 'vi'):
            i18n.set_language(lang)
            tab.retranslate()
            for field, per in planner.PER_PULL.items():
                for pulls in (1, 120, 2_010, 10_000, 99_999, 999_999, 9_999_999, 99_999_999, 200_000_000, 999_999_999,
                              2_000_000_000):
                    if pulls * per > planner.MAX_AMOUNT:
                        continue
                    tab.apply_preset(field, pulls * per)
                    text = tab.pull_labels[field].cget('text')
                    self.assertTrue(text.startswith(f'= {numfmt.number(pulls)} '), text)
                    self.assertEqual(boxes(), empty, (lang, text))
                tab.apply_preset(field, 0)
                self.assertEqual(boxes(), empty, lang)

    def test_phrases_never_split_across_lines(self):
        """'tỉ lệ' (dòng tỉ lệ) và 'K / M / B' (chữ nhắc ô sai, cả tiếng Anh) không bao giờ bị tách ra hai dòng (ảnh chụp:
        '(tỉ' | 'lệ thường gặp)' và 'K / M /' | 'B, ví dụ 25M.'): giữa các chữ đó là dấu cách không ngắt dòng, Tk không
        xuống dòng ở đó. Đo bằng phông thật của tab, ở mọi bề ngang dòng chữ có thể có (từ px(120) của _wrap tới khi vừa
        một dòng). Canvas xuống dòng bằng đúng hàm của ttk.Label (Tk_ComputeTextLayout) và cho biết ký tự đầu mỗi dòng;
        số dòng được so với một nhãn thật cùng style ở mỗi bề ngang."""
        phrase = re.compile(rf'(?i)tỉ[ {NB}]lệ|K[ {NB}]/[ {NB}]M[ {NB}]/[ {NB}]B')
        skin = style_like_app(self.root)
        write(self.dir, 'history.csv', [HEADER_VI, AUTHOR_ROW])
        i18n.set_language('vi')
        tab = self.build(px=skin.px)
        rates, hint = tab.lines['rates'], tab.lines['p90']
        texts = [rates.cget('text')]                    # tỉ lệ thường gặp, điều chỉnh theo 1,883 lần refresh
        write(self.dir, 'history.csv', [HEADER_VI])
        tab.reload_history()
        texts.append(rates.cget('text'))                # tỉ lệ thường gặp
        tab.vars['skystone_owned'].set('1,00')
        tab.recalculate()
        texts.append(hint.cget('text'))                 # chữ nhắc ô sai
        i18n.set_language('en')
        tab.retranslate()
        texts.append(hint.cget('text'))

        style = str(rates.cget('style'))
        self.assertEqual(style, str(hint.cget('style')))
        font = ttk.Style(self.root).lookup(style, 'font')
        space = tkfont.Font(self.root, font=font).metrics('linespace')
        canvas = tk.Canvas(self.root)
        probe = ttk.Label(self.root, style=style, text='x')
        self.root.update_idletasks()
        border = probe.winfo_reqheight() - space        # nhãn một dòng = một dòng chữ + viền

        def lines(text, width):
            item = canvas.create_text(0, 0, text=text, font=font, width=width, anchor='nw')
            starts = sorted({canvas.index(item, f'@0,{y}') for y in range(space // 2, canvas.bbox(item)[3], space)}
                            - {len(text)})
            canvas.delete(item)
            probe.config(text=text, wraplength=width)
            self.root.update_idletasks()
            self.assertEqual(len(starts) * space + border, probe.winfo_reqheight(), (text, width))
            return [text[a:b] for a, b in zip(starts, starts[1:] + [len(text)])]
        for text in texts:
            spans = [m.span() for m in phrase.finditer(text)]
            self.assertTrue(spans, text)
            for width in range(skin.px(120), tkfont.Font(self.root, font=font).measure(text) + 1):
                broken = lines(text, width)
                starts = [len(''.join(broken[:i])) for i in range(1, len(broken))]
                self.assertFalse([s for s in starts for a, b in spans if a < s < b], (width, broken))

    def test_width_fits_tool_size(self):
        """planner-1: tab Kế hoạch (tiếng Việt, lịch sử 1,883 lần refresh) không bao giờ xin rộng hơn phần của nó trong
        cửa sổ cỡ TOOL_SIZE, ở mọi trạng thái, cả khi chưa mở tab (notebook xin chỗ theo tab rộng nhất)."""
        write(self.dir, 'history.csv', [HEADER_VI, AUTHOR_ROW])
        skin = style_like_app(self.root)
        # phần của tab: TOOL_SIZE trừ lề cửa sổ (2 x 14), cột cài đặt bên trái (272), vạch ngăn (2 x 14 + 2), viền notebook
        share = skin.px(TOOL_SIZE[0] - 2 * 14 - 272 - (2 * 14 + 2) - 2)
        states = (
            {},
            {'covenant_wanted': '605', 'skystone_owned': '12,000', 'gold_owned': '25M'},
            {'covenant_wanted': '605', 'mystic_wanted': '10,050', 'gold_owned': '25M'},
            {'mystic_wanted': '39,000'},
            {'covenant_wanted': '5,000', 'mystic_wanted': '50,000', 'gold_owned': '25M'},     # '= 1,000 pulls' hai hàng
            {'covenant_wanted': '9,999,999,999', 'mystic_wanted': '9,999,999,999'},
            {'covenant_wanted': '99999999999999'},
        )
        for lang in ('vi', 'en'):
            i18n.set_language(lang)
            tab = planner.PlannerTab(self.root, skin.px, i18n.t, self.dir, {}, ticked=lambda: NONE_TICKED)
            self.assertEqual(tab.rates['refreshes'], 1883)          # dòng tỉ lệ dài nhất (kèm số lần refresh)
            for values in states:
                for key, var in tab.vars.items():
                    var.set(values.get(key, ''))
                tab.recalculate()
                self.root.update_idletasks()
                self.assertLessEqual(tab.winfo_reqwidth(), share, (lang, values, tab.big.cget('text')))
            tab.destroy()


def main():
    """run_tests.py gọi: chạy cả bộ, trả về True nếu đạt hết."""
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    return unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful()


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
