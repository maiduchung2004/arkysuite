"""What the log file says in runs of the fake game. Standard: specs/LOGS.md."""
from pathlib import Path
import re
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common  # noqa: E402,F401
import i18n  # noqa: E402
import laby  # noqa: E402
from test_loop_fake import Clock, FakeWindow, Game, file_lines, run_bot  # noqa: E402
from test_waits import NEVER, LagGame, play  # noqa: E402


def traces(bot, start=''):
    return [text for level, text in file_lines(bot) if level == 'TRACE' and text.startswith(start)]


class FailureStopTests(unittest.TestCase):
    def test_ignored_taps_end_with_the_place_the_scores_and_an_untranslated_code(self):
        self.addCleanup(i18n.set_language, i18n.get_language())
        i18n.set_language('vi')
        with mock.patch.object(laby, 't', i18n.t), \
                mock.patch.object(laby.LabyrinthBot, 't', staticmethod(i18n.t)):
            _, bot, _, _ = play(ignored={'Direction': NEVER})
        lines = file_lines(bot)
        first = next(i for i, (_, text) in enumerate(lines) if text.startswith('tap N '))
        shape = [(level, re.sub(r'\d+\.\d+', '#', text)) for level, text in lines[first:]]
        self.assertEqual(shape[:6], [step for n in (1, 2, 3) for step in (
            ('TRACE', f'tap N (97, 190) try {n}/3 picture=20 ms: sent'),
            ('TRACE', f'no answer to N in # s, try {n}/3, picture still for # s'))])
        self.assertEqual([level for level, _ in shape[6:]], ['ERROR', 'TRACE', 'TRACE', 'INFO', 'TRACE'])
        self.assertTrue(shape[6][1].startswith('Bấm N 3 lần'), shape[6])
        self.assertRegex(shape[7][1], r'^stop at laby\.py:\d+ way_shut < laby\.py:\d+ go < laby\.py:\d+ at_junction$')
        self.assertTrue(shape[8][1].startswith('[diag] err_stuck frame=960x1 screen=explore route=0/7'), shape[8])
        self.assertRegex(shape[10][1], r'^end: result=failed code=err_stuck .*errors=1 battles=0 lost=0 route=0/7 morale=40$')

    def test_a_picture_that_moves_is_told_apart_from_a_still_one(self):
        class MovingGame(LagGame):
            def frame(self):
                img = super().frame()
                img[:] = int(self.clock.now * 10) % 200
                return img

        def still(kind):
            bot, _ = run_bot(kind(Clock(), ignored={'Direction': NEVER}))
            return [float(text.split('still for ')[1].split()[0]) for text in traces(bot, 'no answer to N')]
        self.assertGreater(min(still(LagGame)), laby.ANSWER_WAIT - 0.5)
        self.assertLess(max(still(MovingGame)), 1.0)

    def test_a_crash_has_its_stack_and_the_last_line(self):
        with mock.patch.object(laby.LabyrinthBot, 'read_morale', side_effect=ValueError('bad number')):
            bot, _ = run_bot(Game(Clock()))
        self.assertRegex(traces(bot, 'stack ')[0], r'^stack ValueError: bad number \| .*laby\.py:\d+ at_junction')
        self.assertIn('code=err_unexpected', file_lines(bot)[-1][1])

    def test_unverified_names_say_what_was_read(self):
        def read(vision, img, screen):
            vision.names_read = {'title': ('Tirel Cast1e', None), 'area': (None, 'TimeoutExpired')}
        with mock.patch('test_loop_fake.FakeVision.labyrinth_id', read):
            game = Game(Clock())
            bot, _ = run_bot(game)
        self.assertEqual(game.taps, [])
        self.assertEqual(traces(bot, 'read on'), ["read on area_select: title='Tirel Cast1e' area=None (TimeoutExpired)"])
        self.assertEqual(len(traces(bot, '[diag] err_labyrinth_unverified ')), 1)


class RoutineTests(unittest.TestCase):
    def test_routine_lines_are_hidden_from_the_log_tab(self):
        bot, _ = run_bot(Game(Clock()))
        self.assertEqual({text.split()[0] for level, text in file_lines(bot) if level == 'STEP'},
                         {'log_skip_button', 'log_object'})

    def test_every_screen_change_is_one_line_with_the_tap_it_answers(self):
        bot, _ = run_bot(Game(Clock()))
        screens = [re.fullmatch(r'screen (.+?) (after \d+ ms|\d+ ms after .+)', text).group(1)
                   for text in traces(bot, 'screen ')]
        self.assertFalse([a for a, b in zip(screens, screens[1:]) if a == b])
        self.assertTrue(traces(bot, 'screen team 0 ms after Select Team'))
        self.assertTrue(traces(bot, 'screen popup portal 0 ms after Clear Portal'))

    def test_a_button_held_back_again_and_again_is_two_lines(self):
        bot, _ = run_bot(Game(Clock(), wander=True))
        held = traces(bot, 'tap Clear Portal')
        self.assertEqual(len(held), 2)
        self.assertTrue(held[0].startswith('tap Clear Portal held back: label moved'), held)
        self.assertRegex(held[1], r'was held back \d+ times in 6\d\.\d s')

    def test_leaving_for_a_paid_retry_has_the_score_before_the_tap(self):
        bot, _ = run_bot(Game(Clock(), losses=['paid']))
        lines = traces(bot)
        said = [text for text in lines if text.startswith('Retry ')]
        self.assertEqual(said, ['Retry not free: score=0.50 bright=1.00 limit=0.75, already used=False'])
        self.assertLess(lines.index(said[0]), next(i for i, text in enumerate(lines) if text.startswith('tap Leave')))

    def test_missing_pictures_have_a_first_and_a_last_line(self):
        class Gap(FakeWindow):
            def capture(self):
                now = self.game.clock.now - self.game.clock.start
                return None if 5.0 <= now < 8.0 else super().capture()
        game = Game(Clock())
        bot, _ = run_bot(game, window=Gap(game))
        self.assertEqual(bot.outcome, 'done', bot.result)
        self.assertEqual(traces(bot, 'no picture'), ['no picture: minimized=False content_width=1280'])
        self.assertRegex(traces(bot, 'picture back')[0], r'^picture back after [23]\.\d s$')


if __name__ == '__main__':
    unittest.main()
