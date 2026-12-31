import datetime
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'shared'))
import run_records  # noqa: E402

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = np = None

NOW = datetime.datetime(2026, 12, 23, 20, 0)


class RunCase(unittest.TestCase):
    def setUp(self):
        self.logs = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.logs, True)

    def log(self, run_id, version='1.9.0', settings='runs: 10', header=True):
        path = os.path.join(self.logs, f'run_{run_id}.log')
        if header:
            run_records.start_log(path, version, 'Idle Forge', 'Steam (1920 × 1080)', 'vi', settings)
        with open(path, 'a', encoding='utf-8') as f:
            f.write('12:00:00 started\n')
        return path

    def runs(self, *rows, running=False):
        return run_records.all_runs(self.logs, rows, running)

    def test_history_rows_meet_their_logs(self):
        path = self.log('20261223_190000')
        self.log('20261223_180000')
        runs = self.runs(('2026-12-23 18:00:01', '2.5', 'Finished', False), ('2026-12-23 19:00:00', '0.1', 'Unknown screen', True))
        self.assertEqual([r.reason for r in runs], ['Unknown screen', 'Finished'])
        self.assertEqual((runs[0].log, runs[0].seconds, runs[1].id), (path, 6, '20261223_180000'))

    def test_a_log_without_history_is_kept_and_named(self):
        self.log('20261223_190000')
        self.log('20261223_180000')
        self.assertEqual([r.reason for r in self.runs()], ['no result recorded'] * 2)
        self.assertEqual([r.reason for r in self.runs(running=True)], ['still running', 'no result recorded'])

    def test_broken_history_rows_and_missing_folder(self):
        self.assertEqual(self.runs((None, None, None, False), ('yesterday', 'x', 'y', True)), [])
        self.assertEqual(run_records.all_runs(os.path.join(self.logs, 'none'), []), [])
        run = self.runs(('2026-12-23 18:00', '', None, True))[0]
        self.assertEqual((run.seconds, run.reason, run.log), (None, '', None))

    def test_the_newest_error_of_the_week_is_reported_and_sent(self):
        rows = [(f'2026-12-23 1{i}:00:00', '1', 'Finished', False) for i in range(5)]
        for i in range(5):
            self.log(f'20261223_1{i}0000')
        error = self.log('20261220_100000', settings='runs: 99', version='1.8.0')
        runs = self.runs(*rows, ('2026-12-20 10:00:00', '3', 'Unknown screen', True))
        self.assertEqual(run_records.reported(runs, NOW).log, error)
        self.assertEqual([r.id for r in run_records.sent(runs, NOW)],
                         ['20261223_140000', '20261223_130000', '20261223_120000', '20261220_100000'])
        lines = dict(run_records.stop_lines(runs, '1.9.0', NOW))
        self.assertRegex(lines['Stop'], r'^Unknown screen · run 2026-12-20 10:00:00 \(UTC[+-]\d\d:\d\d\) · after 180 s$')
        self.assertEqual(lines['Newest run'], '2026-12-23 14:00:00 · Finished')
        self.assertEqual((lines['Version in that run'], lines['Settings in that run']), ('1.8.0', 'runs: 99'))
        late = NOW + datetime.timedelta(days=9)
        self.assertEqual(run_records.reported(runs, late).id, '20261223_140000')
        self.assertEqual(len(run_records.sent(runs, late)), 3)

    def test_lines_without_a_log_or_a_header(self):
        self.assertEqual(run_records.stop_lines([], '1.9.0'), [('Stop', 'no run yet')])
        missing = self.runs(('2026-12-23 18:00:00', '1', 'Lost', True))
        self.assertEqual(run_records.stop_lines(missing, '1.9.0', NOW)[-1], ('Log', 'missing'))
        self.log('20261223_190000', header=False)
        old = self.runs(('2026-12-23 19:00:00', '1', 'Lost', True))
        self.assertEqual([label for label, _ in run_records.stop_lines(old, '1.9.0', NOW)], ['Stop'])

    def test_the_stop_code_comes_from_the_last_end_line(self):
        for code, want in (('err_static', 'err_static'), ('-', None), ('có dấu', None), ('x' * 61, None)):
            path = self.log('20261223_190000')
            with open(path, 'a', encoding='utf-8') as f:
                f.write('12:00:01.000 [TRACE] ' + 'tap Start sent\n' * 900)
                f.write(f'12:00:01.000 [TRACE] end: result=failed code={code} after=61s warnings=0 errors=1\n')
            lines = dict(run_records.stop_lines(self.runs(('2026-12-23 19:00:00', '1', 'Lost', True)), '1.9.0', NOW))
            self.assertEqual(lines.get('Stop code'), want, code)
            os.remove(path)

    def test_same_version_is_not_repeated(self):
        self.log('20261223_190000')
        labels = [label for label, _ in run_records.stop_lines(self.runs(), '1.9.0', NOW)]
        self.assertEqual(labels, ['Stop', 'Game in that run', 'Settings in that run'])

    def test_log_files(self):
        self.log('20261223_190000')
        for name in ('history.csv', 'app_error.log', 'other.txt'):
            open(os.path.join(self.logs, name), 'w').close()
        names = [arc for arc, _ in run_records.log_files(self.logs, self.runs(), NOW)]
        self.assertEqual(names, ['logs/run_20261223_190000.log', 'logs/history.csv', 'logs/app_error.log'])

    def test_a_log_that_cannot_be_written_never_stops_the_run(self):
        run_records.start_log(os.path.join(self.log('20261223_190000'), 'folder.log'), '1.9.0', 'Idle Forge', 'Steam', 'vi', '')

    def test_the_first_run_ever_creates_the_folder(self):
        path = os.path.join(self.logs, 'new', 'run_20261223_190000.log')
        run_records.start_log(path, '1.9.0', 'Idle Forge', 'Steam', 'vi', 'sell=True, upgrade=False')
        with open(path, encoding='utf-8') as f:
            self.assertRegex(f.read(), r'^\d\d:\d\d:\d\d\.\d{3} \[INFO\] Arkysuite 1\.9\.0 \(source\) \| Tool: Idle Forge \| '
                             r'Device: Windows [\d.]+ \| Game: Steam \| Time zone: UTC[+-]\d\d:\d\d \| Language: vi \| '
                             r'Settings: sell=True, upgrade=False\n$')

    def test_the_first_line_of_older_versions_is_read(self):
        path = os.path.join(self.logs, 'run_20261223_190000.log')
        with open(path, 'w', encoding='utf-8') as f:
            f.write('Arkysuite 1.8.0 | Time zone: UTC+07:00 | Game: Steam | Settings: a=1\n19:00:01 x\n')
        header = run_records.Run(NOW, path).header()
        self.assertEqual((header['Version'], header['Game'], header['Settings']), ('1.8.0', 'Steam', 'a=1'))

    def test_prune_logs_keeps_failed_and_good_buckets_and_active_log(self):
        def write_run(run_id, result):
            path = os.path.join(self.logs, f'run_{run_id}.log')
            with open(path, 'w', encoding='utf-8') as f:
                f.write('12:00:00.000 [INFO] start\n')
                if result is not None:
                    f.write(f'12:01:00.000 [TRACE] end: result={result} code=ok after=60s warnings=0 errors=0\n')
            return path

        # 21 failed (including 1 without an end line) and 22 non-failed logs
        write_run('20261201_000000', None)
        for i in range(1, 21):
            write_run(f'20261201_{i:06d}', 'failed')
        for i in range(1, 23):
            write_run(f'20261202_{i:06d}', 'done' if i % 2 else 'stopped')
        active = write_run('20261203_000000', None)
        run_records.prune_logs(self.logs, keep=20, active=active)
        left = sorted(n for n in os.listdir(self.logs) if n.startswith('run_'))
        # Oldest failed (20261201_000000) and 2 oldest non-failed (20261202_000001, 20261202_000002) are deleted
        self.assertNotIn('run_20261201_000000.log', left)
        self.assertIn('run_20261201_000001.log', left)
        self.assertNotIn('run_20261202_000001.log', left)
        self.assertNotIn('run_20261202_000002.log', left)
        self.assertNotIn('run_20261202_000003.log', left)
        self.assertIn('run_20261202_000004.log', left)
        self.assertIn('run_20261203_000000.log', left)
        self.assertEqual(len(left), 40)

    def test_prune_logs_groups_stop_png_with_raw_and_ignores_other_pngs(self):
        for i in range(1, 23):
            stem = f'20261201_{i:06d}_stuck'
            open(os.path.join(self.logs, f'{stem}.png'), 'wb').close()
            open(os.path.join(self.logs, f'{stem}_raw.png'), 'wb').close()
        unrelated = os.path.join(self.logs, 'diagram.png')
        open(unrelated, 'wb').close()
        run_records.prune_logs(self.logs, keep_pictures=20)
        pngs = sorted(n for n in os.listdir(self.logs) if n.endswith('.png'))
        self.assertNotIn('20261201_000001_stuck.png', pngs)
        self.assertNotIn('20261201_000001_stuck_raw.png', pngs)
        self.assertNotIn('20261201_000002_stuck.png', pngs)
        self.assertNotIn('20261201_000002_stuck_raw.png', pngs)
        self.assertIn('20261201_000003_stuck.png', pngs)
        self.assertIn('20261201_000003_stuck_raw.png', pngs)
        self.assertIn('diagram.png', pngs)
        self.assertEqual(len(pngs), 41)

    def test_start_log_prunes_old_logs_and_keeps_new_file(self):
        for i in range(25):
            path = os.path.join(self.logs, f'run_20261201_{i:06d}.log')
            with open(path, 'w', encoding='utf-8') as f:
                f.write('12:00:00.000 [TRACE] end: result=done code=ok after=1s warnings=0 errors=0\n')
        new_path = os.path.join(self.logs, 'run_20261202_000000.log')
        run_records.start_log(new_path, '1.10.3', 'Auto Arena', 'Steam', 'en', 'mode=npc')
        left = sorted(n for n in os.listdir(self.logs) if n.startswith('run_'))
        self.assertIn('run_20261202_000000.log', left)
        self.assertEqual(len(left), 20)


@unittest.skipIf(cv2 is None, 'cv2 is not installed here')
class PictureTest(RunCase):
    ERROR = ('2026-12-23 19:00:00', '1', 'Unknown screen', True)

    def picture(self, name, w=320, h=180, noise=False):
        path = os.path.join(self.logs, *name.split('/'))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        image = np.random.default_rng(1).integers(0, 255, (h, w, 3), np.uint8) if noise else np.full((h, w, 3), 90, np.uint8)
        cv2.imencode(os.path.splitext(name)[1], image)[1].tofile(path)
        return path

    def frames(self, run_id, count, **kw):
        for i in range(1, count + 1):
            self.picture(f'diag/run_{run_id}/{i:02d}_190000_-{count - i}.0s.jpg', **kw)

    def names(self, *rows):
        return [shot.arc for shot in run_records.pictures(self.logs, self.runs(*rows), NOW)]

    def test_stop_screen_first_then_the_newest_frames(self):
        self.log('20261223_190000')
        self.picture('20261223_190059_unknown_screen.png')
        self.picture('20261223_190059_unknown_screen_raw.png', 2560, 1440)
        self.picture('unknown_20261223_190010.png')
        self.picture('20261223_150000_other_run.png')
        self.frames('20261223_190000', 30)
        names = self.names(self.ERROR)
        self.assertEqual(len(names), run_records.MAX_PICTURES)
        self.assertEqual(names[0], 'pictures/20261223_190059_unknown_screen_raw.jpg')
        self.assertEqual(names[1], 'pictures/diag/run_20261223_190000/30_190000_-0.0s.jpg')
        self.assertNotIn('pictures/20261223_150000_other_run.jpg', names)

    def test_time_after_the_name(self):
        self.log('20261223_190000')
        self.picture('unknown_20261223_190059.png')
        self.assertEqual(self.names(self.ERROR), ['pictures/unknown_20261223_190059.jpg'])

    def test_a_run_without_a_result_ends_with_its_log(self):
        path = self.log('20261223_190000')
        end = datetime.datetime(2026, 12, 23, 19, 40).timestamp()
        os.utime(path, (end, end))
        self.picture('20261223_194010_unknown.png')
        self.assertEqual(self.names(), ['pictures/20261223_194010_unknown.jpg'])

    def test_other_error_runs_add_one_picture_each(self):
        for run_id in ('20261223_190000', '20261223_180000', '20261223_170000'):
            self.log(run_id)
            self.frames(run_id, 20)
        names = self.names(self.ERROR, ('2026-12-23 18:00:00', '1', 'Lost', True), ('2026-12-23 17:00:00', '1', 'Finished', False))
        self.assertEqual(len(names), run_records.MAX_PICTURES)
        self.assertEqual([n for n in names if 'run_20261223_190000' not in n],
                         ['pictures/diag/run_20261223_180000/20_190000_-0.0s.jpg'])

    def test_two_failures_close_together_never_give_one_picture_twice(self):
        for run_id in ('20261223_190000', '20261223_190040'):
            self.log(run_id)
        self.picture('20261223_190055_unknown.png')
        names = self.names(self.ERROR, ('2026-12-23 19:00:40', '0.2', 'Lost', True))
        self.assertEqual(names, ['pictures/20261223_190055_unknown.jpg'])

    def test_size_limits(self):
        self.log('20261223_190000')
        self.frames('20261223_190000', 12, w=1280, h=720, noise=True)
        shots = run_records.pictures(self.logs, self.runs(self.ERROR), NOW)
        self.assertGreater(len(shots), 0)
        self.assertLessEqual(sum(len(s.data) for s in shots), run_records.MAX_PICTURE_BYTES)
        self.picture('20261223_190030_wide.png', 3840, 2160)
        first = run_records.pictures(self.logs, self.runs(self.ERROR), NOW)[0]
        self.assertEqual(cv2.imdecode(np.frombuffer(first.data, np.uint8), 1).shape[1], run_records.SEND_WIDTH)

    def test_no_run_or_damaged_pictures(self):
        self.assertEqual(self.names(), [])
        self.log('20261223_190000')
        path = self.picture('20261223_190030_x.png')
        with open(path, 'wb') as f:
            f.write(b'broken')
        self.assertEqual(self.names(self.ERROR), [])

    def test_preview_is_the_picture_that_is_sent(self):
        self.log('20261223_190000')
        self.frames('20261223_190000', 1, w=1280, h=720)
        shot = run_records.pictures(self.logs, self.runs(self.ERROR), NOW)[0]
        small = cv2.imdecode(np.frombuffer(shot.view(160, 90), np.uint8), 1)
        self.assertEqual(small.shape[:2], (90, 160))

    def test_an_unreadable_file_is_left_out(self):
        self.log('20261223_190000')
        self.frames('20261223_190000', 2)
        with mock.patch.object(np, 'fromfile', side_effect=PermissionError):
            self.assertEqual(self.names(self.ERROR), [])

    def test_selected_non_error_run_isolates_pictures_and_joins_sent(self):
        for run_id in ('20261223_190000', '20261223_180000', '20261223_170000', '20261222_160000'):
            self.log(run_id)
            self.frames(run_id, 2)
        runs = self.runs(
            ('2026-12-23 19:00:00', '1', 'Finished', False),
            ('2026-12-23 18:00:00', '1', 'Lost', True),
            ('2026-12-23 17:00:00', '1', 'Stopped', False),
            ('2026-12-22 16:00:00', '1', 'Finished', False),
        )
        chosen = '20261222_160000'
        self.assertEqual(run_records.reported(runs, NOW, selected=chosen).id, chosen)
        self.assertEqual([r.id for r in run_records.sent(runs, NOW, selected=chosen)],
                         ['20261223_190000', '20261223_180000', '20261223_170000', chosen])
        shots = [s.arc for s in run_records.pictures(self.logs, runs, NOW, selected=chosen)]
        self.assertEqual(shots, [
            f'pictures/diag/run_{chosen}/02_190000_-0.0s.jpg',
            f'pictures/diag/run_{chosen}/01_190000_-1.0s.jpg',
        ])
        with mock.patch.object(run_records, 'datetime', mock.Mock(now=lambda: NOW)):
            items, default_id = run_records.run_choices(runs, lang='vi', limit=2, include_id=chosen)
        self.assertEqual(default_id, '20261223_180000')
        self.assertEqual([rid for rid, _ in items], ['20261223_190000', '20261223_180000', chosen])
        self.assertEqual(run_records.short_duration(3900, 'vi'), '1h 5p')
        self.assertEqual(run_records.short_duration(870, 'vi'), '14p 30s')
        self.assertEqual(run_records.short_duration(45, 'vi'), '45s')
        self.assertEqual(run_records.short_duration(3900, 'en'), '1h 5m')
        self.assertEqual(run_records.short_duration(870, 'en'), '14m 30s')
        self.assertEqual(run_records.short_duration(45, 'en'), '45s')
        self.assertIn('23/12 19:00 · 1p 0s · ', items[0][1])
        no_secs = self.runs(
            ('2026-12-24 10:00:00', None, 'Stopped', False),
            ('2026-12-24 09:00:00', 14.5, 'Finished', False),
        )
        en_items, _ = run_records.run_choices(no_secs, lang='en')
        self.assertEqual(en_items[0][1], '24/12 10:00 · Stopped')
        self.assertEqual(en_items[1][1], '24/12 09:00 · 14m 30s · Finished')
        self.assertEqual(run_records.find_run_id(runs, '2026-12-22 16:00:00'), chosen)
        self.assertEqual(run_records.find_run_id(runs, '2026-12-22 16:00'), chosen)
        self.assertEqual(run_records.find_run_id(runs, f'run_{chosen}'), chosen)
        self.assertIsNone(run_records.find_run_id(runs, '2020-01-01 00:00:00'))


if __name__ == '__main__':
    unittest.main()
