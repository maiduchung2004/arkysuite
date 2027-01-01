import os
import sys
import tempfile
import unittest
from unittest import mock

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import _common        # noqa: E402,F401
import mask           # noqa: E402
import screens        # noqa: E402
import vision         # noqa: E402
from tracker import Tracker     # noqa: E402

FIXTURES = ('04_pick.jpg', '09_pick.jpg', '16_stage.jpg', '20_banned.jpg')
WIDTH, HEIGHT = 960, 540
PLACE = {'vs_logo': (405, 192), 'pill_vs': (162, 496), 'preban_title': (61, 55), 'preban_time': (683, 425), 'pill_preban': (790, 404)}
VS_PILL_OPP = 688, 496
VS_RANK_CENTRE = 774, 63
HEADER_RANK_Y, HEADER_RANK_LEFT, HEADER_RANK_RIGHT = 27, 79, 671
FIRST_WORD = {'pill_vs': (slice(7, 18), slice(28, 58)), 'pill_preban': (slice(5, 17), slice(28, 58))}
DIGITS = {'0': ((1, 0), (4, 0), (5, 2), (5, 10), (4, 12), (1, 12), (0, 10), (0, 2), (1, 0)), '1': ((0, 2), (3, 0), (3, 12)),
          '2': ((0, 3), (1, 0), (4, 0), (5, 3), (0, 12), (5, 12)), '3': ((0, 1), (4, 0), (5, 3), (3, 6), (5, 9), (4, 12), (0, 11)),
          '4': ((4, 12), (4, 0), (0, 9), (6, 9)), '5': ((5, 0), (1, 0), (0, 6), (4, 5), (5, 9), (3, 12), (0, 11)),
          '7': ((0, 0), (5, 0), (2, 12)), '8': ((2, 6), (0, 3), (2, 0), (5, 3), (0, 9), (2, 12), (5, 9), (2, 6)),
          '9': ((5, 5), (2, 7), (0, 4), (1, 0), (4, 0), (5, 3), (5, 9), (3, 12), (0, 11)),
          '#': ((0, 4), (6, 4), (4, 4), (4, 0), (3, 12), (3, 8), (0, 8), (6, 8), (1, 8), (1, 12), (2, 0))}


def load(name):
    return cv2.imdecode(np.fromfile(os.path.join(HERE, 'fixtures', name), np.uint8), cv2.IMREAD_COLOR)


def resized(img, height):
    interp = cv2.INTER_AREA if height < img.shape[0] else cv2.INTER_CUBIC
    return cv2.resize(img, (round(img.shape[1] * height / img.shape[0]), height), interpolation=interp)


def paste(img, picture, at):
    x, y = at
    h, w = picture.shape[:2]
    img[y:y + h, x:x + w] = picture if picture.ndim == 3 else picture[..., None]


def warm(gray):
    return (gray[..., None] * np.float32((0.5, 0.78, 1.0))).astype(np.uint8)


def number(text, peak=100):
    """Digits are 13 px tall like the rank word, on the same baseline as the rank template (19 px)."""
    glyphs = []
    for char in text:
        points = np.int32(DIGITS[char]) * 8 + (12, 8)
        big = np.zeros((19 * 8, 8 * 8), np.uint8)
        cv2.polylines(big, [points + (0, 12)], False, 255, 13, cv2.LINE_AA)
        glyphs.append(cv2.resize(big, (8, 19), interpolation=cv2.INTER_AREA))
    return (np.hstack(glyphs).astype(np.float32) * peak / 255).astype(np.uint8)


class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cache = tempfile.TemporaryDirectory()
        with mock.patch.object(vision, 'CACHE', os.path.join(cls.cache.name, 'vision_cache.npz')):
            cls.vision = vision.DraftVision()
        cls.reader = screens.ScreenReader()
        cls.masker = mask.Masker(cls.vision, cls.reader)
        cls.fixtures = {name: load(name) for name in FIXTURES}

    @classmethod
    def tearDownClass(cls):
        cls.cache.cleanup()

    def read(self, img, stage='label'):
        canon = self.vision.canon(img)
        return self.reader.read(canon, self.vision.label(canon)[0] if stage == 'label' else stage)

    def template(self, name):
        return self.reader.templates[name]

    def is_filled(self, img, x0, x1, y0, y1):
        """The box is measured on a 540 px tall image."""
        k = img.shape[0] / HEIGHT
        return (img[round(y0 * k):round(y1 * k), round(x0 * k):round(x1 * k)] == mask.FILL).all()

    def paste_rank(self, img, text, side, x_gap=0):
        w = text.shape[1]
        left = HEADER_RANK_LEFT + x_gap if side == 'me' else HEADER_RANK_RIGHT - x_gap - w
        area = (78, 290) if side == 'me' else (482, 671)
        img[26:48, area[0]:area[1]] = 4
        paste(img, warm(text), (left, HEADER_RANK_Y))
        return left

    def vs_screen(self, pills=('me',), rank='silver'):
        img = np.zeros((HEIGHT, WIDTH, 3), np.uint8)
        paste(img, self.template('vs_logo'), PLACE['vs_logo'])
        for x in (96, 623):
            img[126:482, x:x + 241] = 170
        for side in pills:
            paste(img, self.template('pill_vs'), PLACE['pill_vs'] if side == 'me' else VS_PILL_OPP)
        img[43:91, 706] = 60
        if rank is not None:
            text = self.template('rank_' + rank) if isinstance(rank, str) else rank
            x, y = VS_RANK_CENTRE
            paste(img, text, (x - text.shape[1] // 2, y - text.shape[0] // 2))
        return img

    def preban_screen(self, pill=True):
        img = np.full((HEIGHT, WIDTH, 3), 10, np.uint8)
        paste(img, (self.vision.labels['ready'][..., None] * np.float32((0.6, 0.35, 0.15))).astype(np.uint8), (353, 20))
        for name in ('preban_title', 'preban_time') + (('pill_preban',) if pill else ()):
            paste(img, self.template(name), PLACE[name])
        return img

    def empty_board(self):
        img = np.zeros((HEIGHT, WIDTH, 3), np.uint8)
        paste(img, self.vision.labels['ready'], (353, 20))
        for y in (90, 165, 240, 315, 390):
            img[y:y + 62, 14:180] = img[y:y + 62, 580:730] = 50
        paste(img, warm(self.template('rank_silver')), (HEADER_RANK_RIGHT - 40, HEADER_RANK_Y))
        return img


CALIB = os.path.join(os.path.dirname(HERE), 'calib', 'epic_seven_1.0.1057')
NO_CARDS = (None,) * 5
REAL_DRAFT = (
    ('vs_first_me', None, None, None), ('preban_first_me', None, None, None),
    ('draft_my_turn', 'my_turn', NO_CARDS, NO_CARDS),
    ('draft_opp_turn', 'opp_turn', ('c5089', None, None, None, None), ('c1118', None, None, None, None)),
    ('draft_opp_turn_2', 'opp_turn', ('c5089', 'c1091', 'c2129', None, None), ('c1118', 'c1179', None, None, None)),
    ('draft_my_turn_2', 'my_turn', ('c5089', 'c1091', 'c2129', 'c1060', None), ('c1118', 'c1179', 'c2027', 'c2070', None)),
    ('draft_my_turn_3', 'my_turn', ('c5089', 'c1091', 'c2129', 'c1060', 'c2113'), ('c1118', 'c1179', 'c2027', 'c2070', None)),
    ('draft_opp_turn_3', 'opp_turn', ('c5089', 'c1091', 'c2129', 'c1060', 'c1176'), ('c1118', 'c1179', 'c2027', 'c2070', None)),
    ('draft_ban', 'ban', ('c5089', 'c1091', None, 'c1060', 'c1176'), ('c1118', 'c1179', None, 'c2070', 'c5009')),
    ('draft_ready', 'ready', ('c5089', 'c1091', 'c2129', None, 'c1176'), ('c1118', 'c1179', 'c2027', 'c2070', 'c5009')))
REAL_PREBANS = ['c2188', 'c2187', 'c2076', 'c2181']
NAMES_AND_PORTRAITS = (202, 400, 0, 86), (630, 789, 0, 86), (0, 86, 0, 86), (912, 1200, 0, 86)
NO_DRAFT = ('battle_start', 'battle_last', 'result_victory_opening', 'result_victory', 'result_victory_closing', 'world_arena')


@unittest.skipUnless(os.path.isdir(CALIB), 'no draft-helper/calib')
class RealWideDraft(Case):
    """A real BlueStacks 2400x1080 match: the game draws 2368 wide, leaving a 16 px border on each side."""

    def load(self, name):
        return cv2.imdecode(np.fromfile(os.path.join(CALIB, name + '_2400x1080.png'), np.uint8), cv2.IMREAD_COLOR)

    def test_screens_before_the_draft(self):
        self.assertEqual(self.read(self.load('vs_first_me')), {'screen': 'vs', 'first_pick': 'me', 'rank': None})
        self.assertEqual(self.read(self.load('preban_first_me')), {'screen': 'preban', 'first_pick': 'me', 'rank': None})

    def test_every_hero_is_read(self):
        for name, stage, me, opp in REAL_DRAFT:
            img = self.load(name)
            read = self.vision.read(img)
            with self.subTest(name=name):
                self.assertEqual(read and read['stage'], stage)
                if stage:
                    self.assertEqual([[card['hero'] for card in read[side]] for side in ('me', 'opp')], [list(me), list(opp)])
                    self.assertEqual(self.read(img)['rank'], 'placement')
                    got = self.masker.mask(img)
                    self.assertEqual((got.screen, got.ranks), (stage, {'me': True, 'opp': True}))
                    self.assertEqual(self.read(got.image), self.read(img))
                    self.assertEqual(self.vision.read(got.image), read)
                    for area in NAMES_AND_PORTRAITS:
                        self.assertTrue(self.is_filled(got.image, *area), area)
                if stage in ('my_turn', 'opp_turn'):
                    self.assertEqual([preban['hero'] for preban in read['prebans']], REAL_PREBANS)

    def test_names_never_show_on_the_screens_before_the_draft(self):
        """The whole area with both names, ranks and portraits is filled; the kept boxes show the same as on a 16:9 window."""
        for name, screen, areas in (('vs_first_me', 'vs', ((0, 1200, 0, 160), (0, 268, 0, 540), (695, 790, 0, 540), (928, 1200, 0, 540))),
                                    ('preban_first_me', 'preban', ((0, 466, 0, 54), (520, 1200, 0, 54), (0, 151, 0, 540), (882, 1200, 0, 400),
                                                                   (1012, 1200, 0, 540)))):
            img = self.load(name)
            with self.subTest(name=name):
                got = self.masker.mask(img)
                self.assertEqual((got.screen, got.reason, got.ranks), (screen, None, {'me': False, 'opp': False}))
                self.assertEqual(got.image.shape, img.shape)
                self.assertEqual(self.read(got.image), self.read(img))
                for area in areas:
                    self.assertTrue(self.is_filled(got.image, *area), area)
                self.assertTrue((got.image[:, 240:2160] == self.masker.mask(img[:, 240:2160]).image).all())

    def test_nothing_is_read_after_the_draft(self):
        for name in NO_DRAFT:
            img = self.load(name)
            self.assertIsNone(self.vision.read(img), name)
            self.assertEqual(self.read(img), {'screen': None, 'first_pick': None, 'rank': None}, name)


class SideBars(unittest.TestCase):
    def test_only_screens_wider_than_the_game_draws_have_side_bars(self):
        for (w, h), bar in {(960, 540): 0, (1920, 1080): 0, (2340, 1080): 0, (2368, 1080): 0, (2400, 1080): 16, (1200, 540): 8,
                            (2520, 1080): 76, (3200, 1440): 64 / 3}.items():
            self.assertAlmostEqual(vision.side_bar(w, h), bar, msg=(w, h))

    def test_edge_places_start_at_the_side_bars(self):
        plain, wide = (np.zeros((540, w, 3), np.uint8) for w in (1184, 1200))
        for x, anchor, moved in ((100, 'l', 8), (1000, 'c', 8), (1900, 'r', 8)):
            self.assertAlmostEqual(vision.DraftVision._x(wide, x, anchor) - vision.DraftVision._x(plain, x, anchor), moved)
            self.assertAlmostEqual(screens.Frame(wide).x(x, anchor), vision.DraftVision._x(wide, x, anchor))


class Screens(Case):
    def test_vs_screen(self):
        for pills, rank, first_pick in ((('me',), 'silver', 'me'), (('opp',), 'master', 'opp'), ((), 'silver', None),
                                        (('me', 'opp'), None, None)):
            with self.subTest(pills=pills):
                self.assertEqual(self.read(self.vs_screen(pills, rank)), {'screen': 'vs', 'first_pick': first_pick, 'rank': rank})

    def test_preban_window(self):
        self.assertEqual(self.read(self.preban_screen()), {'screen': 'preban', 'first_pick': 'me', 'rank': None})
        self.assertEqual(self.read(self.preban_screen(pill=False)), {'screen': 'preban', 'first_pick': None, 'rank': None})

    def test_preban_window_wins_over_dimmed_ready(self):
        self.assertEqual(self.read(self.preban_screen(), 'ready')['screen'], 'preban')
        self.assertIsNone(self.read(self.preban_screen(), 'my_turn')['screen'])

    def test_label_without_the_word_first_is_not_first_pick(self):
        for name, img in (('pill_vs', self.vs_screen()), ('pill_preban', self.preban_screen())):
            with self.subTest(name=name):
                x, y = PLACE[name]
                rows, columns = FIRST_WORD[name]
                img[y + rows.start:y + rows.stop, x + columns.start:x + columns.stop] = 250
                self.assertIsNone(self.read(img)['first_pick'])
                with mock.patch.object(screens, 'PILL_MIN', 0.75):
                    self.assertEqual(self.read(img)['first_pick'], 'me')

    def test_empty_board(self):
        img = self.empty_board()
        self.assertEqual(self.read(img), {'screen': 'empty_board', 'first_pick': None, 'rank': 'silver'})
        self.assertIsNone(self.read(img, 'my_turn')['screen'])
        img[170:222, 30:100] = (30, 60, 160)
        self.assertIsNone(self.read(img)['screen'])

    def test_real_boards(self):
        for name, img in self.fixtures.items():
            with self.subTest(name=name):
                self.assertEqual(self.read(img), {'screen': None, 'first_pick': None, 'rank': 'master'})

    def test_window_sizes(self):
        for height in (480, 720, 1080, 1440):
            with self.subTest(height=height):
                self.assertEqual(self.read(resized(self.vs_screen(), height)), {'screen': 'vs', 'first_pick': 'me', 'rank': 'silver'})
                self.assertEqual(self.read(resized(self.preban_screen(), height)),
                                 {'screen': 'preban', 'first_pick': 'me', 'rank': None})
                self.assertEqual(self.read(resized(self.fixtures['09_pick.jpg'], height))['rank'], 'master')

    def test_wide_window_with_the_screen_in_the_middle(self):
        for img, screen in ((self.vs_screen(), 'vs'), (self.preban_screen(), 'preban')):
            wide = cv2.copyMakeBorder(img, 0, 0, 120, 120, cv2.BORDER_CONSTANT)
            self.assertEqual((self.read(wide)['screen'], self.read(wide)['first_pick']), (screen, 'me'))

    def test_other_pictures(self):
        noise = np.random.default_rng(1).integers(0, 255, (HEIGHT, WIDTH, 3), np.uint8)
        nothing = {'screen': None, 'first_pick': None, 'rank': None}
        for value in (0, 128, 255):
            self.assertEqual(self.read(np.full_like(noise, value)), nothing)
        self.assertEqual(self.read(noise), nothing)
        for name in ('vs_logo', 'pill_vs', 'preban_title', 'preban_time'):
            alone = np.full((HEIGHT, WIDTH, 3), 90, np.uint8)
            paste(alone, self.template(name), PLACE[name])
            self.assertEqual(self.read(alone), nothing)

    def test_rank_with_a_number_is_not_read(self):
        silver = self.template('rank_silver')
        for side in ('me', 'opp'):
            img = self.empty_board()
            self.paste_rank(img, silver, side)
            self.assertEqual(self.reader.header_rank(img, side), 'silver')
            for text in (np.hstack([silver, number('12')]), np.hstack([number('7'), silver]), number('12')):
                img = self.empty_board()
                self.paste_rank(img, text, side)
                self.assertIsNone(self.reader.header_rank(img, side))
        for text in (np.hstack([silver, number('1')]), np.hstack([number('12'), silver])):
            self.assertIsNone(self.read(self.vs_screen(rank=text))['rank'])

    def test_no_screen_starts_a_draft(self):
        for img in (self.vs_screen(), self.preban_screen(), self.empty_board()):
            tracker = Tracker()
            for tick in range(20):
                self.assertEqual(tracker.update(tick / 4, self.vision.read(img, tracker.known)), [])
            self.assertIsNone(tracker.draft)


TALL = {'1:1': 1, '5:4': 5 / 4, '4:3': 4 / 3, '3:2': 3 / 2, '16:10': 16 / 10, '1726:1080': 1726 / 1080}


class TallScreens(Case):
    """No real draft narrower than 16:9 exists: 16:9 pictures are put where the game draws on such screens."""

    def tall(self, img, ratio):
        h, w = img.shape[:2]
        rows = round(w / ratio)
        out, y = np.random.default_rng(1).integers(0, 255, (rows, w, 3), np.uint8), (rows - h) // 2
        out[y:y + h] = img
        return out, y

    def test_same_reading_and_masking_as_16x9(self):
        pictures = {**self.fixtures, 'vs': self.vs_screen(), 'preban': self.preban_screen(), 'empty': self.empty_board()}
        for name, source in pictures.items():
            for height in (540, 720, 1080):
                img = resized(source, height)
                read, screen, masked = self.vision.read(img), self.read(img), self.masker.mask(img)
                for ratio, value in TALL.items():
                    picture, y = self.tall(img, value)
                    with self.subTest(name=name, height=height, ratio=ratio):
                        self.assertEqual(self.vision.read(picture), read)
                        self.assertEqual(self.read(picture), screen)
                        got = self.masker.mask(picture)
                        self.assertEqual((got.screen, got.reason, got.ranks), (masked.screen, masked.reason, masked.ranks))
                        if masked.image is not None:
                            self.assertEqual(got.image.shape, picture.shape)
                            self.assertTrue((got.image[y:y + height] == masked.image).all())
                            self.assertTrue((got.image[:y] == mask.FILL).all() and (got.image[y + height:] == mask.FILL).all())

    def test_sizes_whose_band_is_not_a_whole_number_of_rows(self):
        for name, source in self.fixtures.items():
            for w, h in ((1512, 1080), (1726, 1080), (1080, 1080), (1366, 1024)):
                band = round(w * 9 / 16)
                twin = cv2.resize(source, (w, band), interpolation=cv2.INTER_AREA)
                picture, y = self.tall(twin, w / h)
                with self.subTest(name=name, size=(w, h)):
                    self.assertEqual(picture.shape[:2], (h, w))
                    heroes = lambda img: [[card['hero'] for card in self.vision.read(img)[side]] for side in ('me', 'opp')]
                    self.assertEqual(heroes(picture), heroes(source))
                    self.assertEqual(self.read(picture), self.read(source))
                    got = self.masker.mask(picture)
                    self.assertIsNone(got.reason)
                    self.assertTrue((got.image[:y] == mask.FILL).all() and (got.image[y + band:] == mask.FILL).all())

    def test_only_upright_and_tiny_pictures_do_not_fit(self):
        for (w, h), fits in {(960, 540): True, (1366, 768): True, (1080, 1080): True, (1280, 1024): True, (1440, 1080): True,
                             (3840, 1080): True, (540, 300): True, (540, 540): True, (720, 1280): False, (1079, 1080): False,
                             (500, 500): False, (520, 290): False}.items():
            with self.subTest(size=(w, h)):
                self.assertEqual(self.vision.fits(np.zeros((h, w, 3), np.uint8)), fits)


class Masking(Case):
    def test_same_reading_after_masking(self):
        for name, img in self.fixtures.items():
            for picture in (img, resized(img, 480), resized(img, 1080)):
                with self.subTest(name=name, size=picture.shape):
                    original = picture.copy()
                    got = self.masker.mask(picture)
                    self.assertIsNone(got.reason)
                    self.assertTrue((picture == original).all())
                    self.assertEqual(got.image.shape, picture.shape)
                    self.assertTrue(got.ranks['opp'])
                    reading = self.vision.read(picture)
                    known = {side: [card['hero'] or card['guess'] for card in reading[side]] for side in ('me', 'opp')}
                    self.assertEqual(self.vision.read(got.image), reading)
                    self.assertEqual(self.vision.read(got.image, known), self.vision.read(picture, known))
                    self.assertEqual(self.read(got.image), self.read(picture))

    def test_names_portraits_and_roster_are_covered(self):
        for name, img in self.fixtures.items():
            got = self.masker.mask(img).image
            for area in ((0, 78, 0, 86), (200, 305, 0, 80), (495, 618, 0, 80), (673, 960, 0, 86), (740, 960, 0, 540), (0, 335, 51, 86), (460, 673, 51, 86)):
                with self.subTest(name=name, area=area):
                    self.assertTrue(self.is_filled(got, *area))

    def test_drawn_names_never_show(self):
        img = self.vision.canon(self.fixtures['09_pick.jpg'])
        clean = self.masker.mask(img).image
        for colour in ((245, 245, 245), (120, 120, 120), (40, 170, 230)):
            for text, at in (('NAME', (210, 42)), ('CLAN', (225, 62)), ('LONGNAMEOFCLAN', (480, 62)), ('LONGNAMEOFPLAYER', (400, 300)),
                             ('NAMEOFPLAYER', (750, 250))):
                painted = img.copy()
                cv2.putText(painted, text, at, cv2.FONT_HERSHEY_SIMPLEX, 0.5, colour, 1, cv2.LINE_AA)
                with self.subTest(text=text, colour=colour):
                    self.assertTrue((self.masker.mask(painted).image == clean).all())

    def test_white_text_reaching_the_turn_text_is_refused(self):
        img = self.fixtures['09_pick.jpg'].copy()
        cv2.putText(img, 'LONGNAMEOFPLAYER', (300, 62), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (250, 250, 250), 2, cv2.LINE_AA)
        self.assertIsNone(self.masker.mask(img).image)

    def test_unknown_rank_stays_but_a_number_never_shows(self):
        master, silver = self.template('rank_master'), self.template('rank_silver')
        word = np.hstack([master[:, :22], silver[:, 22:]])
        space = np.zeros((19, 2), np.uint8)
        for side in ('me', 'opp'):
            img = self.vision.canon(self.fixtures['09_pick.jpg'])
            self.paste_rank(img, word, side)
            got = self.masker.mask(img)
            self.assertIsNone(self.reader.header_rank(img, side))
            self.assertTrue(got.ranks[side], (side, got.reason))
            for digits in ('1', '4', '7', '12', '35', '#8', '#12', '408', '1290'):
                drawn = number(digits)
                for before, after in ((word, None), (np.hstack([word, space]), None), (master, None), (None, word), (None, None)):
                    parts = [part for part in (before, drawn, after) if part is not None]
                    img = self.vision.canon(self.fixtures['09_pick.jpg'])
                    left = self.paste_rank(img, np.hstack(parts), side) + (before.shape[1] if before is not None else 0)
                    got = self.masker.mask(img)
                    with self.subTest(side=side, digits=digits, parts=len(parts)):
                        self.assertIsNotNone(got.image, got.reason)
                        self.assertTrue(self.is_filled(got.image, left + 2, left + drawn.shape[1] - 2, 30, 42))

    def test_number_touching_an_unknown_rank_never_shows(self):
        master, silver = self.template('rank_master'), self.template('rank_silver')
        word = np.hstack([master[:, :22], silver[:, 22:38]])
        for side in ('me', 'opp'):
            for digit in '234578':
                drawn = number(digit)
                ink = np.flatnonzero(drawn.max(axis=0) > 30)
                img = self.vision.canon(self.fixtures['09_pick.jpg'])
                left = self.paste_rank(img, np.hstack([word, drawn[:, ink[0]:ink[-1] + 1]]), side) + word.shape[1]
                with self.subTest(side=side, digit=digit):
                    self.assertTrue(self.is_filled(self.masker.mask(img).image, left, left + 5, 30, 42))

    def test_moved_header_is_refused(self):
        img = self.fixtures['09_pick.jpg'].copy()
        img[60:200] = img[75:215].copy()
        self.assertEqual(self.masker.mask(img).reason, 'header not where expected')

    def test_vs_screen(self):
        got = self.masker.mask(self.vs_screen())
        self.assertEqual((got.screen, got.ranks), ('vs', {'me': False, 'opp': True}))
        self.assertEqual(self.read(got.image), self.read(self.vs_screen()))
        self.assertTrue(self.is_filled(got.image, 96, 337, 60, 482))
        self.assertTrue(self.is_filled(got.image, 623, 704, 0, 482))
        numbered = self.masker.mask(self.vs_screen(rank=np.hstack([self.template('rank_silver'), number('12')])))
        self.assertEqual(numbered.ranks, {'me': False, 'opp': False})
        self.assertTrue(self.is_filled(numbered.image, 640, 960, 0, 160))

    def test_vs_screen_still_moving_is_refused(self):
        moving = self.vs_screen()
        moving[483:488, 98:333] = 200
        self.assertEqual(self.masker.mask(moving).reason, 'VS screen still moving')

    def test_wide_vs_and_preban_screens(self):
        for img in (self.vs_screen(), self.preban_screen()):
            masked = self.masker.mask(img)
            for width in (1080, 1170, 1200, 1260, 1920):
                side = (width - WIDTH) // 2
                wide = cv2.copyMakeBorder(img, 0, 0, side, side, cv2.BORDER_CONSTANT, value=(20, 20, 20))
                for x in (10, width - side + 5):
                    cv2.putText(wide, 'NAME', (x, 62), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (245, 245, 245), 1, cv2.LINE_AA)
                got = self.masker.mask(wide)
                with self.subTest(screen=masked.screen, width=width):
                    self.assertEqual((got.screen, got.ranks), (masked.screen, masked.ranks))
                    self.assertTrue((got.image[:, side:side + WIDTH] == masked.image).all())
                    self.assertTrue((got.image[:, :side] == mask.FILL).all() and (got.image[:, side + WIDTH:] == mask.FILL).all())

    def test_wide_screen_not_proven_to_be_in_the_middle_is_refused(self):
        gap = np.zeros((HEIGHT, 120, 3), np.uint8)
        vs = self.vs_screen()
        for img in (np.hstack([vs[:, :380], gap, vs[:, 380:600], gap, vs[:, 600:]]),
                    np.hstack([gap, self.vs_screen(pills=()), gap])):
            self.assertEqual(self.read(img)['screen'], 'vs')
            self.assertEqual(self.masker.mask(img).reason, 'wide screen not drawn in the middle')

    def test_preban_window_hides_the_faint_text_behind_its_title(self):
        img = self.preban_screen()
        title = img[55:80, 61:244]
        faint = np.zeros_like(title)
        cv2.putText(faint, 'CLAN NAME', (2, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (45, 45, 45), 1, cv2.LINE_AA)
        np.maximum(title, faint, out=title)
        got = self.masker.mask(img)
        self.assertEqual(got.screen, 'preban')
        self.assertTrue(self.is_filled(got.image, 0, 345, 0, 54) and self.is_filled(got.image, 430, 960, 0, 54))
        covered = got.image[55:80, 61:244]
        self.assertTrue((covered[title.max(axis=2) <= 45] == mask.FILL).all())
        self.assertEqual(self.read(got.image), self.read(img))

    def test_thin_text_between_the_title_words_is_covered_in_a_big_window(self):
        clean = resized(self.preban_screen(), 1440)
        img = clean.copy()
        img[150:210, (323, 523)] = 90
        got = self.masker.mask(img)
        self.assertEqual(got.screen, 'preban')
        self.assertTrue((got.image == self.masker.mask(clean).image).all())

    def test_preban_window_still_fading_is_refused(self):
        window = self.preban_screen()
        for colour, thickness in (((245, 245, 245), 1), ((110, 180, 230), 1), ((200, 200, 200), 14)):
            board = self.empty_board()
            board[:52] = window[:52]
            cv2.putText(board, 'SERVER NAME', (64, 74), cv2.FONT_HERSHEY_SIMPLEX, 0.7, colour, thickness, cv2.LINE_AA)
            for height in (HEIGHT, 1080):
                for opacity in (0.5, 0.6, 0.7, 0.8):
                    faded = resized(cv2.addWeighted(window, opacity, board, 1 - opacity, 0), height)
                    with self.subTest(colour=colour, height=height, opacity=opacity):
                        self.assertEqual(self.read(faded)['screen'], 'preban')
                        got = self.masker.mask(faded)
                        self.assertEqual((got.image, got.reason), (None, 'pre-ban window still moving'))

    def test_dim_preban_title_is_refused_on_a_black_background(self):
        img = self.preban_screen()
        img[55:80, 61:244] = img[55:80, 61:244] * 0.8
        self.assertEqual(self.masker.mask(img).reason, 'pre-ban window still moving')

    def test_settled_preban_window_is_offered(self):
        for height in (480, HEIGHT, 720, 1080, 1440):
            img = resized(self.preban_screen(), height)
            saved = cv2.imdecode(cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 88])[1], cv2.IMREAD_COLOR)
            for picture in (img, saved):
                with self.subTest(height=height, saved=picture is saved):
                    got = self.masker.mask(picture)
                    self.assertEqual((got.screen, got.reason), ('preban', None))
                    self.assertEqual(self.read(got.image), {'screen': 'preban', 'first_pick': 'me', 'rank': None})

    def test_preban_window_hides_the_hero_list_behind_its_right_side(self):
        for pill in (True, False):
            img = self.preban_screen(pill)
            cv2.putText(img, 'HERO LIST', (765, 200), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (45, 45, 45), 1, cv2.LINE_AA)
            got = self.masker.mask(img).image
            with self.subTest(pill=pill):
                self.assertTrue(self.is_filled(got, 762, 960, 0, 401) and self.is_filled(got, 762, 960, 435, 540))
                self.assertEqual(self.is_filled(got, 762, 960, 401, 435), not pill)

    def test_anything_doubtful_is_refused(self):
        good = self.fixtures['09_pick.jpg']
        for name, img in {'grey': good[..., 0], 'four channels': np.dstack([good, good[..., 0]]), 'float': good.astype(np.float32),
                          'none': None, 'empty': np.zeros((0, 0, 3), np.uint8), 'narrow': good[:, :900],
                          'small': resized(good, 280), 'black': np.zeros_like(good), 'half covered': good // 3}.items():
            with self.subTest(name=name):
                got = self.masker.mask(img)
                self.assertIsNone(got.image)
                self.assertTrue(got.reason)

    def test_any_error_is_refused(self):
        for target, name in ((self.reader, 'read'), (self.reader, 'header_rank'), (self.vision, 'label'), (self.vision, 'canon')):
            with mock.patch.object(target, name, side_effect=cv2.error('broken')):
                got = self.masker.mask(self.fixtures['09_pick.jpg'])
            self.assertEqual((got.image, got.reason), (None, 'error: error'))


if __name__ == '__main__':
    unittest.main()
