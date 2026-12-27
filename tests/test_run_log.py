import ctypes
import os
import re
import sys
import tempfile
import tkinter as tk
import types
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared'))
import bot_base  # noqa: E402
import report  # noqa: E402
import run_log  # noqa: E402

LINE = re.compile(r'\d\d:\d\d:\d\d\.\d{3} \[(INFO|BUY|WARN|ERROR|DONE|STEP|TRACE)\] (\S.*)')


class Bot(run_log.RunLog):
    def __init__(self, folder):
        self.logfile, self.shown = os.path.join(folder, 'run.log'), []

    def on_log(self, line, level):
        self.shown.append((line, level))

    def lines(self):
        with open(self.logfile, encoding='utf-8') as f:
            return [LINE.fullmatch(line).groups() for line in f.read().splitlines()]


class WriterTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.bot = Bot(folder.name)

    def test_every_level_has_the_same_form(self):
        self.bot.log('Started')
        self.bot.log('Battles won: 1', 'win')
        self.bot.step('Skipped dialogue')
        self.bot.trace('tap Ready (10, 20)')
        self.assertEqual(self.bot.lines(), [('INFO', 'Started'), ('BUY', 'Battles won: 1'), ('STEP', 'Skipped dialogue'),
                                            ('TRACE', 'tap Ready (10, 20)')])
        self.assertEqual([level for _, level in self.bot.shown], ['info', 'win', 'step'])
        self.assertRegex(self.bot.shown[0][0], r'^\d\d:\d\d:\d\d Started$')

    def test_a_trace_that_fails_never_reaches_the_run(self):
        self.bot.trace(lambda: None.screen)
        self.assertEqual(self.bot.lines(), [('TRACE', 'trace failed: AttributeError')])

    def test_a_crash_is_one_line_without_folders(self):
        try:
            open(os.path.join(os.path.expanduser('~'), 'no such\nfolder', 'x'))
        except OSError as e:
            self.bot.trace_crash(e)
            self.bot.trace_stop(e)
        (_, crash), (_, stop) = self.bot.lines()
        self.assertRegex(crash, r'^stack \w+Error: .* \| test_run_log\.py:\d+ test_a_crash')
        self.assertRegex(stop, r'^stop at test_run_log\.py:\d+ test_a_crash\S+$')
        self.assertNotIn('Users', crash)

    def test_a_stop_says_if_the_game_window_still_answers(self):
        self.bot.win = types.SimpleNamespace(hwnd=ctypes.windll.user32.GetDesktopWindow())
        self.bot.trace_stop(ValueError())
        self.assertEqual(self.bot.lines()[-1], ('TRACE', 'game window answers Windows: yes'))

    def test_one_kept_picture_is_not_called_a_moving_one(self):
        kept = bot_base.DiagBuffer(5, 0)
        kept.remember(np.zeros((20, 20, 3), np.uint8))
        self.assertEqual(kept.still(), 'too few pictures kept to tell if it moves')
        kept.remember(np.zeros((20, 20, 3), np.uint8))
        self.assertRegex(kept.still(), r'^picture still for \d+\.\d s$')

    def test_pictures_of_stopped_runs_never_push_out_those_of_failed_runs(self):
        kept, root = bot_base.DiagBuffer(8, 0), os.path.join(os.path.dirname(self.bot.logfile), 'diag')
        for shade in range(6):
            kept.remember(np.full((20, 20, 3), shade * 40, np.uint8))
        kept.dump(os.path.join(root, 'run_1'), root, 2)
        for n in range(2, 6):
            kept.dump(os.path.join(root, f'stopped_{n}'), root, 2, 3)
        self.assertEqual(sorted(os.listdir(root)), ['run_1', 'stopped_4', 'stopped_5'])
        self.assertEqual([len(os.listdir(os.path.join(root, f))) for f in ('run_1', 'stopped_5')], [6, 3])

    def test_paths_are_shortened_to_the_file(self):
        self.bot.log(r'Tapped Start 3 times. Image: C:\Users\Nguyễn Văn\App Data\logs\1_stuck.png. Tap 1/3 (https://x.dev/a/b)', 'error')
        self.assertEqual(self.bot.lines()[0][1], 'Tapped Start 3 times. Image: …/1_stuck.png. Tap 1/3 (https://x.dev/a/b)')
        self.assertIn(r'C:\Users', self.bot.shown[0][0])

    def test_the_last_line_counts_warnings_and_errors(self):
        self.bot.log('slow', 'warn')
        self.bot.log('lost', 'error')
        self.bot.trace_end('failed', 'unknown_screen', 61.4, battles=3)
        self.assertEqual(self.bot.lines()[-1][1], 'end: result=failed code=unknown_screen after=61s warnings=1 errors=1 battles=3')

    def test_a_log_that_cannot_be_written_is_no_error(self):
        self.bot.logfile = os.path.dirname(self.bot.logfile)
        self.bot.log('Started')
        self.assertEqual(len(self.bot.shown), 1)


class ViewTest(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.box = tk.Text(self.root, state='disabled')
        self.view = run_log.LogView(self.box, ('info', 'win', 'warn', 'error', 'done'))

    def shown(self):
        return self.box.get('1.0', 'end-1c').splitlines()

    def test_neighbours_that_differ_only_in_numbers_are_one_line(self):
        for i in range(1, 4):
            self.view.add(f'10:00:0{i} Refreshed ({i}/1,000).')
        self.view.add('10:00:09 Bought Mystic (#1).', 'win')
        self.view.add('10:00:10 Refreshed (4/1,000).')
        self.assertEqual(self.shown(), ['10:00:03  Refreshed (3/1,000). ×3', '10:00:09  Bought Mystic (#1).',
                                        '10:00:10  Refreshed (4/1,000).'])
        self.assertEqual(len(self.view.text().splitlines()), 5)
        self.assertEqual(self.view.text(2).splitlines()[0], '10:00:09  Bought Mystic (#1).')

    def test_results_and_warnings_are_never_folded(self):
        for level in ('win', 'win', 'warn', 'warn'):
            self.view.add('10:00:01 Battles won: 1.', level)
        self.assertEqual(len(self.shown()), 4)

    def test_routine_and_trace_lines_are_hidden_and_do_not_break_a_fold(self):
        self.view.add('10:00:01 Refreshed (1).')
        self.view.add('10:00:02 Skipped', 'step')
        self.view.add('10:00:03 Refreshed (2).')
        self.assertEqual(self.shown(), ['10:00:03  Refreshed (2). ×2'])

    def test_a_text_of_several_lines_is_never_folded(self):
        for _ in range(2):
            self.view.add('10:00:01 Scan 1:\nmatch 0.9')
        self.assertEqual(len(self.shown()), 4)

    def test_a_very_long_run_keeps_the_newest_lines(self):
        self.view.MOST_SHOWN = 10
        for i in range(30):
            self.view.add(f'10:00:01 {"ab"[i % 2]}{i}', 'win')
        self.assertEqual((len(self.shown()), self.shown()[-1]), (10, '10:00:01  b29'))

    def test_clear(self):
        self.view.add('10:00:01 Refreshed (1).')
        self.view.clear()
        self.view.add('10:00:02 Refreshed (2).')
        self.assertEqual((self.shown(), self.view.text()), (['10:00:02  Refreshed (2).'], '10:00:02  Refreshed (2).'))


class ReportTextTest(unittest.TestCase):
    def test_a_long_log_keeps_its_first_lines_and_its_end(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'run.log')
            with open(path, 'w', encoding='utf-8', newline='\n') as f:
                f.write('first line\n' + 'đang chạy\n' * 300_000 + 'last line\n')
            text = report._read_text(path)
        self.assertTrue(text.startswith('first line\n') and text.endswith('last line\n'))
        self.assertIn('\n[lines cut here]\nđang chạy\n', text)
        self.assertLess(len(text.encode()), report.TEXT_LIMIT + 100)
        self.assertNotIn('\ufffd', text)


class FrozenCaptureTest(unittest.TestCase):
    def test_still_secs_tracks_identical_frames(self):
        buf = bot_base.DiagBuffer(5, 0)
        frame = np.zeros((10, 10, 3), np.uint8)
        buf.remember(frame, now=100.0)
        self.assertIsNone(buf.still_secs())
        buf.remember(frame, now=105.5)
        self.assertAlmostEqual(buf.still_secs(), 5.5)
        other = np.full((10, 10, 3), 255, np.uint8)
        buf.remember(other, now=106.0)
        self.assertAlmostEqual(buf.still_secs(), 0.0)

    def test_is_picture_frozen_checks_diff_and_capability(self):
        a = np.zeros((8, 8, 3), np.uint8)
        b = np.full((8, 8, 3), 10, np.uint8)
        self.assertEqual(bot_base.is_picture_frozen(types.SimpleNamespace(CAN_FREEZE_CAPTURE=True), a, b), (False, None))
        self.assertEqual(bot_base.is_picture_frozen(types.SimpleNamespace(), a, a.copy()), (False, None))
        self.assertEqual(bot_base.is_picture_frozen(types.SimpleNamespace(CAN_FREEZE_CAPTURE=True), a, a.copy()), (True, None))
        occ = types.SimpleNamespace(capture_blocked=lambda: 'occluded')
        self.assertEqual(bot_base.is_picture_frozen(occ, a, a.copy()), (True, 'occluded'))

    def test_recover_frozen_capture_modes(self):
        a = np.zeros((8, 8, 3), np.uint8)
        b = np.full((8, 8, 3), 200, np.uint8)

        def run(auto_restore, blocked, frames):
            clock = [0.0]
            events = []
            win = types.SimpleNamespace(
                capture_blocked=lambda: blocked,
                reset_capture=lambda: events.append('reset'),
                wake_no_focus=lambda: events.append('wake') or True,
            )
            it = iter(frames)
            res = bot_base.recover_frozen_capture(
                win, a, auto_restore, lambda: next(it, a),
                lambda s: clock.__setitem__(0, clock[0] + s), lambda: clock[0],
                lambda msg: events.append(msg() if callable(msg) else msg),
                lambda msg, lvl='info': events.append((lvl, msg)), 'woke', limit=1.0)
            return res, events

        (resumed, img, _), events = run(True, 'occluded', [a, b])
        self.assertTrue(resumed)
        self.assertTrue(np.array_equal(img, b))
        self.assertIn('reset', events)
        self.assertIn('wake', events)
        self.assertIn(('warn', 'woke'), events)

        for reason in ('locked', 'cloaked'):
            (resumed, _, _), events = run(True, reason, [a, b])
            self.assertTrue(resumed)
            self.assertIn('reset', events)
            self.assertNotIn('wake', events)

        (resumed, _, _), events = run(False, 'occluded', [a] * 10)
        self.assertFalse(resumed)
        self.assertIn('reset', events)
        self.assertNotIn('wake', events)

    def test_trace_stop_logs_blocked_state_when_available(self):
        with tempfile.TemporaryDirectory() as folder:
            bot = Bot(folder)
            bot.win = types.SimpleNamespace(capture_blocked=lambda: 'occluded')
            bot.trace_stop(ValueError())
            self.assertEqual(bot.lines()[-1], ('TRACE', 'game window state: blocked=occluded'))


if __name__ == '__main__':
    unittest.main()
