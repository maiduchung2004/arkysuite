"""python tests/test_iphone.py"""
import os
import shutil
import sys
import tempfile
import textwrap
import time
import unittest
from unittest import mock

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
from _common import widened     # noqa: E402
import app            # noqa: E402
import gamewin        # noqa: E402
import iphone_check   # noqa: E402
import screens        # noqa: E402
import vision         # noqa: E402
import watch          # noqa: E402
from tracker import SIDES     # noqa: E402

FAKE_FEED = textwrap.dedent('''
    import json, os, sys, time
    out, step = sys.stdout.buffer, 0
    folder = os.path.dirname(os.path.abspath(__file__))
    script = open(os.path.join(folder, 'script.txt'), encoding='ascii').read().split()
    def send(head, body=b''):
        out.write(json.dumps(head).encode('ascii') + b'\\n' + body)
        out.flush()
    def play(word):
        kind, _, detail = word.partition(':')
        if kind == 'problem':
            send({'ok': False, 'problem': detail})
        elif kind == 'ready':
            send({'ok': True})
        elif kind == 'picture':
            data = open(os.path.join(folder, detail), 'rb').read()
            send({'ok': True, 'size': len(data)}, data)
        elif kind == 'cut':
            send({'ok': True, 'size': 5000}, b'short')
            sys.exit(1)
        elif kind == 'noise':
            send(['tap'])
        elif kind == 'die':
            sys.exit(1)
        elif kind == 'hang':
            time.sleep(60)
    while script and not script[0].startswith(('picture', 'cut', 'hang_shot')):
        play(script.pop(0))
    while line := sys.stdin.buffer.readline():
        if line.strip() == b'end':
            open(os.path.join(folder, 'ended.txt'), 'w').close()
            break
        if not script:
            continue
        word = script.pop(0)
        play(word)
        while word.startswith('problem') and script and script[0].startswith(('problem', 'ready')):
            play(script.pop(0))
''')


def load(name):
    return cv2.imdecode(np.fromfile(os.path.join(HERE, 'fixtures', name), np.uint8), cv2.IMREAD_COLOR)


class FeedFolder(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(self.remove)
        self.screens = []

    def remove(self):
        for screen in self.screens:
            screen.close()
        for name in os.listdir(self.folder):
            os.remove(os.path.join(self.folder, name))
        os.rmdir(self.folder)

    def path(self, name):
        return os.path.join(self.folder, name)

    def save(self, name, img):
        cv2.imencode('.png', img)[1].tofile(self.path(name))

    def screen(self, *script):
        for name, text in (('feed.py', FAKE_FEED), ('script.txt', ' '.join(script))):
            with open(self.path(name), 'w', encoding='ascii') as f:
                f.write(text)
        self.screens.append(gamewin.IPhoneScreen([sys.executable, self.path('feed.py')]))
        return self.screens[-1]

    def wait(self, check, seconds=10):
        end = time.monotonic() + seconds
        while not check() and time.monotonic() < end:
            time.sleep(0.02)
        self.assertTrue(check())


class IPhoneScreenTest(FeedFolder):
    def test_a_picture_and_a_clean_end(self):
        img = np.full((828, 1792, 3), 40, np.uint8)
        img[:, :900] = 200
        self.save('a.png', img)
        screen = self.screen('ready', 'picture:a.png')
        self.wait(screen.find)
        np.testing.assert_array_equal(screen.capture(), img)
        feed = screen._feed
        screen.close()
        self.assertEqual((feed.poll(), os.path.exists(self.path('ended.txt')), screen.alive(), screen.capture()), (0, True, False, None))

    def test_each_problem_has_its_status(self):
        for word, status in (('no_device', 'iphone_wait'), ('not_trusted', 'iphone_wait'), ('locked', 'iphone_wait'),
                             ('no_service', 'iphone_setup'), ('other', 'iphone_wait')):
            screen = self.screen('problem:' + word)
            self.wait(lambda: not screen.find() and screen.problem == word)
            self.assertEqual((screen.waiting(), screen.capture()), (status, None))
            screen.close()

    def test_connects_after_problems_and_after_a_lost_phone(self):
        self.save('a.png', np.zeros((828, 1792, 3), np.uint8))
        screen = self.screen('problem:no_device', 'problem:locked', 'ready', 'picture:a.png', 'problem:other', 'ready', 'picture:a.png')
        self.wait(screen.find)
        self.assertIsNotNone(screen.capture())
        self.assertIsNone(screen.capture())
        self.wait(screen.find)
        self.assertIsNotNone(screen.capture())

    def test_slow_answer_ends_the_feed(self):
        with mock.patch.object(gamewin, 'CLOCK_GAP', 0.3):
            screen = self.screen('ready', 'hang_shot', 'hang')
            self.wait(screen.find)
            feed, started = screen._feed, time.monotonic()
            self.assertIsNone(screen.capture())
            self.assertLess(time.monotonic() - started, 3)
        self.assertIsNotNone(feed.poll())
        self.assertFalse(screen.alive())

    def test_a_feed_that_says_nothing_is_started_again(self):
        with mock.patch.object(gamewin, 'END_AFTER', 0.2), mock.patch.object(gamewin, 'CLOCK_GAP', 0.2):
            screen = self.screen('hang')
            screen.find()
            feed = screen._feed
            self.wait(lambda: not screen.find() and screen._feed is not feed)
            self.assertIsNotNone(feed.poll())

    def test_a_feed_that_dies_is_started_at_most_once_a_second(self):
        screen, starts = self.screen('die'), []
        popen = gamewin.subprocess.Popen
        with mock.patch.object(gamewin.subprocess, 'Popen', side_effect=lambda *a, **k: starts.append(time.monotonic()) or popen(*a, **k)):
            self.wait(lambda: not screen.find() and len(starts) == 3)
        self.assertTrue(all(later - earlier >= gamewin.FEED_START_GAP for earlier, later in zip(starts, starts[1:])), starts)

    def test_broken_answers_never_give_a_picture(self):
        with open(self.path('bad.png'), 'wb') as f:
            f.write(b'not a picture')
        for script in (('ready', 'picture:bad.png'), ('ready', 'cut'), ('ready', 'hang_shot', 'noise'), ('ready', 'hang_shot', 'die')):
            screen = self.screen(*script)
            with mock.patch.object(gamewin, 'CLOCK_GAP', 1.0):
                self.wait(screen.find)
                self.assertIsNone(screen.capture(), script)
            screen.close()

    def test_trim(self):
        img = np.zeros((828, 1792, 3), np.uint8)
        self.assertIs(gamewin.trimmed(img, 0), img)
        self.assertEqual(gamewin.trimmed(img, 10).shape, (828, 1792 - 2 * 15, 3))


class SourceSwitchTest(FeedFolder):
    def feed_command(self, script='feed.py', python=True, frozen=False):
        base = self.path('ios')
        os.makedirs(base, exist_ok=True)
        exe = os.path.join(self.folder, '.venv-ios', 'Scripts', 'python.exe')
        open(os.path.join(base, 'feed.py'), 'w').close()
        os.makedirs(os.path.dirname(exe), exist_ok=True)
        open(exe, 'w').close()
        if not python:
            os.remove(exe)
        value = {gamewin.FEED_VARIABLE: os.path.join(base, script)} if script else {}
        environ = {k: v for k, v in os.environ.items() if k != gamewin.FEED_VARIABLE}
        with mock.patch.dict(os.environ, {**environ, **value}, clear=True), mock.patch.object(sys, 'frozen', frozen, create=True):
            return gamewin.iphone_feed(), gamewin.source_names()

    def remove(self):
        shutil.rmtree(self.folder)

    def test_only_with_the_switch_the_script_and_its_python(self):
        both = ('steam', 'emulator')
        self.assertEqual(self.feed_command(script=None), (None, both))
        self.assertEqual(self.feed_command(script='missing.py'), (None, both))
        self.assertEqual(self.feed_command(python=False), (None, both))
        self.assertEqual(self.feed_command(frozen=True), (None, both))
        command, names = self.feed_command()
        self.assertEqual(([os.path.basename(part) for part in command], names), (['python.exe', 'feed.py'], (*both, 'iphone')))

    def test_saved_source_without_the_switch(self):
        with open(self.path('settings.json'), 'w', encoding='utf-8') as f:
            f.write('{"source": "iphone"}')
        for names, source in ((('steam', 'emulator'), 'steam'), (('steam', 'emulator', 'iphone'), 'iphone')):
            with mock.patch.object(app, 'SOURCES', names):
                self.assertEqual(app.load_settings(self.path('settings.json'))['source'], source)

    def test_pictures_of_the_iphone_are_never_offered(self):
        self.assertFalse(app.Watcher('x', None, source='iphone').ask_pictures)
        self.assertTrue(app.Watcher('x', None, source='emulator').ask_pictures)

    def test_every_source_has_a_first_status(self):
        for source in ('steam', 'emulator', 'iphone'):
            self.assertIn(app.FIRST_STATUS[source], app.STATUS)


class WatchIPhoneTest(FeedFolder):
    def test_reads_a_wide_draft_and_waits_when_the_cable_is_pulled(self):
        names, reader = ('09_pick', '16_stage', '20_banned'), vision.DraftVision()
        for name in names:
            self.save(name + '.png', widened(load(name + '.jpg')))
        screen = self.screen('ready', 'picture:09_pick.png', 'picture:16_stage.png', 'problem:no_device', 'ready', 'picture:20_banned.png')
        reads, statuses, rec, stop = [], [], mock.Mock(), mock.Mock()
        rec.feed.side_effect = lambda _, img: reads.append(None if img is None else reader.read(img))
        stop.is_set.side_effect = lambda: sum(read is not None for read in reads) == 3
        stop.wait.side_effect = lambda _: time.sleep(0.05)
        with mock.patch.object(gamewin, 'IPhoneScreen', return_value=screen):
            watch.watch_game(rec, lambda code, detail: statuses.append((code, detail)), stop, 'iphone')
        self.assertEqual([read['stage'] for read in reads if read], ['opp_turn', 'ban', 'ready'])
        self.assertEqual({status for status in statuses}, {('iphone_wait', None), ('ok', (2400, 1080))})
        self.assertEqual(statuses[-1], ('ok', (2400, 1080)))
        self.assertIsNone(screen._feed)
        for name, read in zip(names, (read for read in reads if read)):
            seen = reader.read(load(name + '.jpg'))
            for side in SIDES:
                self.assertEqual([card['hero'] for card in read[side]], [card['hero'] for card in seen[side]], name)


class PictureCheckTest(FeedFolder):
    def test_finds_cut_and_direction(self):
        for i, name in enumerate(('09_pick', '20_banned')):
            img = cv2.resize(widened(load(name + '.jpg'), 2338, inset=22), (1792, 828), interpolation=cv2.INTER_AREA)
            self.save(f'{i}.png', cv2.rotate(img, cv2.ROTATE_180))
        lines = []
        best = iphone_check.check(self.folder, vision.DraftVision(), screens.ScreenReader(), out=lines.append)
        self.assertEqual(best[0], True)
        self.assertTrue(9 <= best[1] <= 13, best)
        self.assertIn('turned by 180 degrees', '\n'.join(lines))

    def test_nothing_to_read(self):
        self.assertIsNone(iphone_check.check(self.folder, None, None, out=lambda line: None))
        self.save('black.png', np.zeros((828, 1792, 3), np.uint8))
        self.assertIsNone(iphone_check.check(self.folder, vision.DraftVision(), screens.ScreenReader(), out=lambda line: None))


if __name__ == '__main__':
    unittest.main()
