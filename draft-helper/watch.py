"""python watch.py                  # no UI: print events and suggestions, Ctrl+C to stop
python watch.py --video match.mp4   # dry run on a full-screen game recording"""
import argparse
import ctypes
import datetime
import glob
import json
import os
import re
import shutil
import sys
import threading
import time

import cv2

import advisor
import art
import doubts
import mask
import run_records
import screens
import stove
import vision
from doubts import DRAFT_DIR_RE
from i18n import t
from run_log import RunLog
from tracker import SIDES, Tracker

OUT = os.path.join(stove.DATA, 'logs', 'drafts')
LOOKS = os.path.join(stove.DATA, 'data', 'doubt_looks.json')
IDLE, ACTIVE = 1.0, 0.25
KEEP_DRAFTS = 30
MAX_DRAFTS_BYTES = 300 << 20
MAX_SHOT_H = 1080
SHOT_QUALITY = 88
STAGE_TEXT = {'my_turn': 'your turn', 'opp_turn': "opponent's turn", 'ban': 'final ban', 'ready': 'formation'}
SIDE_TEXT = {'me': 'YOU', 'opp': 'OPP'}
KEEP_LOGS = 20
SHORT_RUN = 30
END_LINE = re.compile(r'end: result=(\w+) code=(\S+) after=(\d+)s')
NEAR_LABEL = 0.60     # best of 462 game pictures without a draft: 0.53
SCREEN_READS = 2
SLOW_PICTURE = 2.0


def _folder_size(path):
    total = 0
    for dp, _, fns in os.walk(path):
        for fn in fns:
            try:
                total += os.path.getsize(os.path.join(dp, fn))
            except OSError:
                pass
    return total


def prune_drafts(out=OUT, keep=KEEP_DRAFTS, max_bytes=MAX_DRAFTS_BYTES, active=None):
    """Always keeps the `active` folder (match being recorded) and never touches unknown folders or files."""
    if not os.path.isdir(out):
        return
    active_abs = os.path.abspath(active) if active else None
    try:
        names = os.listdir(out)
    except OSError:
        return
    dirs = []
    for name in sorted(names, reverse=True):
        if not DRAFT_DIR_RE.fullmatch(name):
            continue
        path = os.path.join(out, name)
        if not os.path.isdir(path):
            continue
        if active_abs and os.path.abspath(path) == active_abs:
            continue
        dirs.append(path)
    kept = used = 0
    for path in dirs:
        size = _folder_size(path)
        if kept < keep and (kept == 0 or used + size <= max_bytes):
            kept += 1
            used += size
        else:
            shutil.rmtree(path, ignore_errors=True)


def write_draft(d, names):
    result = d.to_dict()
    result['names'] = {c: names.get(c, c) for s in ('me', 'opp') for c in result['picks'][s] + result['prebans'][s] if c}
    result['saved_at'] = datetime.datetime.now().isoformat(timespec='seconds')
    with open(os.path.join(d.folder, 'draft.json'), 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    return result


def logged_runs(logs):
    """Runs of run_records, newest first, with the result from their last line. An older file without that line: the
    tool died, so it counts as failed."""
    runs = []
    for path in sorted(glob.glob(os.path.join(logs, 'run_*.log')), reverse=True):
        name = run_records.LOG_NAME.fullmatch(os.path.basename(path))
        if not name:
            continue
        try:
            started = datetime.datetime.strptime(name.group(1), run_records.ID_FORMAT)
            with open(path, 'rb') as f:
                f.seek(max(0, os.path.getsize(path) - 1000))
                end = END_LINE.search(f.read().decode('utf-8', errors='replace'))
        except (OSError, ValueError):
            continue
        result, code, seconds = end.groups() if end else (None, 'no end line', None)
        runs.append(run_records.Run(started, path, code, result == 'failed' or (end is None and bool(runs)), end and int(seconds)))
    return runs


def runs_to_report(logs):
    """Every visit to another tool ends a run, so short ones would push out the runs that show something."""
    return [run for n, run in enumerate(logged_runs(logs)) if n == 0 or run.failed or run.seconds >= SHORT_RUN]


def prune_logs(logs):
    runs = logged_runs(logs)
    for failed in (True, False):
        for run in [run for run in runs if run.failed is failed][KEEP_LOGS:]:
            try:
                os.remove(run.log)
            except OSError:
                pass


class WatchLog(RunLog):
    """The log file of one start of the watcher; this tool has no Log tab. A line that comes after the end line is dropped.
    A function given to `trace` may return None: nothing to say."""

    def __init__(self, logs):
        self.logs, self.logfile, self.running, self.failure = logs, '', False, None
        self._lock = threading.Lock()

    def begin(self, version, game, language, settings):
        at = datetime.datetime.now()
        while os.path.exists(path := os.path.join(self.logs, f'run_{at:{run_records.ID_FORMAT}}.log')):
            at += datetime.timedelta(seconds=1)
        self.logfile = path
        run_records.start_log(path, version, 'Draft Helper', game, language, settings)
        self.running = True
        prune_logs(self.logs)

    def on_log(self, line, level):
        pass

    def _write_log(self, text, level='INFO', now=None):
        if text is None:
            return
        if str(text).startswith('trace failed'):
            if text == self.failure:
                return
            self.failure = text
        with self._lock:
            if self.running:
                super()._write_log(text, level, now)

    def trace_end(self, *args, **totals):
        super().trace_end(*args, **totals)
        with self._lock:
            self.running = False


def card_text(cell):
    """guess:score:gap:gain, with a ? when that was not enough to name the hero."""
    return f"{'' if cell['hero'] else '?'}{cell['guess']}:{cell['score']:.2f}:{cell['gap']:.2f}:{cell['gain']:.2f}"


def board_text(reading):
    parts = [(side, reading[side]) for side in SIDES] + [('prebans', reading['prebans'] or ())]
    return ' | '.join(' '.join([name, *map(card_text, cells)]) for name, cells in parts if cells)


class ScreenLog:
    """A screen counts from its second read in a row: a score on the limit must not fill the log."""

    def __init__(self):
        self.name, self.since, self.first, self.count = None, None, None, 0
        self.other_reads, self.best, self.near = 0, 0.0, False

    def feed(self, t, name, score):
        """Returns the line to write or None. score: of the turn label."""
        if name == self.name:
            self.other_reads, self.count = self.other_reads + self.count, 0
            self.best = max(self.best, score)
            if name == 'unknown' and score >= NEAR_LABEL and not self.near:
                self.near = True
                return f'turn label not accepted: score={score:.2f} limit={vision.LABEL_MIN}'
            return None
        if self.count == 0 or name != self.first[0]:
            self.other_reads, self.count, self.first = self.other_reads + self.count, 0, (name, t)
        self.count += 1
        if self.count < SCREEN_READS:
            return None
        line = f'screen {name} label={score:.2f}'
        if self.name:
            line += f' after {(self.first[1] - self.since) * 1000:.0f} ms of {self.name}'
            if self.name == 'unknown':
                line += f' best_label={self.best:.2f}'
            if self.other_reads:
                line += f' other_reads={self.other_reads}'
        self.name, self.since, self.count = name, self.first[1], 0
        self.other_reads, self.best, self.near = 0, score, False
        return line


class Recorder:
    """`lock` keeps the UI's reads / edits of tracker.draft from interleaving with a read. clock(): now in the
    time base of `feed`; a game image is timed before capture because BlueStacks ADB capture is slow.
    log: events for the console; trace: WatchLog.trace, lines for the run log."""

    def __init__(self, out=OUT, log=print, adviser=None, looks=LOOKS, version='', ask_pictures=True, kept=None,
                 trace=lambda text: None):
        self.vision, self.tracker, self.adviser = vision.DraftVision(), Tracker(), adviser
        self.reader, self.before = screens.ScreenReader(), screens.LobbyWatch()
        self.doubts = doubts.Collector(mask.Masker(self.vision, self.reader), looks, version, ask_pictures)
        self.board_seen, self.quiet_reads, self.read_at = False, 0, None
        self.out, self.log, self.kept, self.trace = out, log, kept, trace
        self.screen_log, self.facts, self.last_reading = ScreenLog(), None, None
        self.reads = self.drafts = 0
        self.slowest = 0.0
        self.lock = threading.RLock()
        self.clock = time.monotonic
        self.frames = 0
        self._shown = None

    def name(self, code):
        return self.vision.names.get(code, code) if code else '?'

    def feed(self, t, img):
        """Image reading (15-20 ms) stays outside `lock` so the UI never waits.
        Pre-match screens (screens) must never be fed to Tracker."""
        with self.lock:
            known = self.tracker.known and {s: list(cards) for s, cards in self.tracker.known.items()}
            drafting = self.tracker.draft is not None
        began = time.perf_counter()
        glance = self.vision.glance(img) if img is not None else None
        seen = self.reader.read(*glance[:2]) if glance else screens.NOTHING
        if drafting and seen['screen'] == 'empty_board':
            seen = {**seen, 'screen': None}
        reading = self.vision.read(img, known, glance) if glance and not seen['screen'] else None
        if glance:
            self.reads, self.slowest = self.reads + 1, max(self.slowest, time.perf_counter() - began)
            self.trace(lambda: self.screen_log.feed(t, seen['screen'] or glance[1] or 'unknown', glance[2]))
        with self.lock:
            self.before.feed(t, seen)
            self._note_read(t, glance, reading is not None or seen['screen'] is not None)
            saved = False
            for kind, data in self.tracker.update(t, reading):
                if kind == 'end':
                    self.finish(data)
                elif kind == 'start':
                    data.folder = os.path.join(self.out, datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')[:-3])
                    os.makedirs(data.folder)
                    self.doubts.start(data)
                    self.before.started(data)
                    self.frames = 0
                    self.drafts += 1
                    saved = False
                    prune_drafts(self.out, active=data.folder)
                    self.log('--- new draft ---')
                    self.trace(lambda: f'draft start no={self.drafts} limits: hero score={vision.HERO_MIN} gap={vision.HERO_GAP} '
                               f'gain={vision.CARD_GAIN_LOCKED}, preban score={vision.PREBAN_MIN} gap={vision.PREBAN_GAP} '
                               f'gain={vision.PREBAN_GAIN_MIN}')
                else:
                    if not saved:
                        self._save(img, kind, reading)
                        saved = True
                    self._print(kind, data)
                    self.trace(lambda: self._event_line(kind, data, reading))
            self.last_reading = reading or self.last_reading
            if self.doubts.feed(t, reading, img, glance and glance[0], seen['rank']):
                self._save(img, 'final', reading)
            if self.tracker.draft:
                self.before.follow(self.tracker.draft)
            self.trace(self._facts_line)
            if self.adviser and self.tracker.draft:
                self._advise(self.tracker.draft)
            return self.tracker.draft is not None or (self.lobby is not None and glance is not None)

    @property
    def lobby(self):
        return self.before.lobby

    def _note_read(self, t, glance, board):
        """board_seen: the last read saw a draft board or pre-match screen.
        quiet_reads: consecutive reads up to read_at that saw none."""
        self.read_at, self.board_seen = t, board
        self.quiet_reads = 0 if board or glance is None else self.quiet_reads + 1

    def _advise(self, d):
        if d.stage in ('my_turn', 'ban'):
            v = advisor.view(self.adviser, d)
            if v['kind'] in ('pick', 'ban') and v != self._shown:
                self._shown = v
                self.log('\n'.join('    > ' + x for x in advisor.lines(self.adviser, v)))

    def _save(self, img, kind, reading=None):
        self.frames += 1
        if img.shape[0] > MAX_SHOT_H:
            w = round(img.shape[1] * MAX_SHOT_H / img.shape[0])
            img = cv2.resize(img, (w, MAX_SHOT_H), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, SHOT_QUALITY])
        if ok:
            name = f'{self.frames:02d}_{kind}.jpg'
            buf.tofile(os.path.join(self.tracker.draft.folder, name))
            self.doubts.saved(name, reading)

    def _print(self, kind, data):
        d = self.tracker.draft
        if kind == 'stage':
            self.log(f'[{STAGE_TEXT[data]}]')
        elif kind == 'pick':
            side, i, hero = data
            self.log(f'  {SIDE_TEXT[side]} pick #{d.pick_no(side, i) or "?"}: {self.name(hero)}')
        elif kind == 'banned':
            side, hero = data
            self.log(f'  {SIDE_TEXT[side]} hero banned: {self.name(hero)}')

    def _event_line(self, kind, data, reading):
        if kind == 'stage':
            return f'board {data} {board_text(reading)}'
        d = self.tracker.draft
        side, i, hero = data if kind == 'pick' else (data[0], d.banned[data[0]], data[1])
        cell = reading[side][i]
        return (f"{kind} {side} card={i + 1} no={d.pick_no(side, i) or '?'} {hero} {self.name(hero)} "
                f"score={cell['score']:.2f} gap={cell['gap']:.2f} gain={cell['gain']:.2f}")

    def _facts_line(self):
        d = self.tracker.draft
        board = d or self.lobby
        if board is None:
            self.facts = None
            return None
        how = 'label' if d is None else 'hand' if d.fixed.get('first_pick') else 'turns' if d._first_confirmed or d._first else 'label'
        facts = board.first_pick, how if board.first_pick else None, board.rank
        if facts == self.facts or not any(facts):
            return None
        self.facts = facts
        return 'first_pick={} from={} opp_rank={}'.format(*facts)

    def _end_line(self, d, result, count):
        cells = lambda side: ','.join(self.name(hero) for hero in result['prebans'][side])
        line = (f"draft end complete={'yes' if result['complete'] else 'no'} after={d.last - d.start:.0f}s first_pick={d.first_pick} "
                f"prebans me={cells('me')} opp={cells('opp')} unsure_pictures={count}")
        return line if result['complete'] or not self.last_reading else f'{line} | last board {board_text(self.last_reading)}'

    def finish(self, d):
        result = write_draft(d, self.vision.names)
        count = self.doubts.finish(d)
        self.trace(lambda: self._end_line(d, result, count))
        self.last_reading = self.facts = None
        pb = result['prebans']
        self.log(f"pre-bans  YOU: {', '.join(map(self.name, pb['me']))} | OPP: {', '.join(map(self.name, pb['opp']))}")
        self.log(f"--- draft {'complete' if result['complete'] else 'INCOMPLETE'}: {d.folder} ---")
        prune_drafts(self.out)
        if self.kept:
            self.kept(d.folder, count, d.last)

    def close(self):
        with self.lock:
            if self.tracker.draft:
                self.finish(self.tracker.draft)
                self.tracker.draft = None


def status_text(code, value):
    """code: as in watch_game plus 'loading', 'error', 'video', 'ended'.
    value: window size (w, h), the error, or the video name."""
    if code in ('video', 'ended'):
        return value
    w, h = value if isinstance(value, tuple) else (None, None)
    return t('watch_' + code, w=w, h=h, error=value)


def window_facts(game):
    """What the capture source knows about itself; not every source has every field."""
    facts = {'problem': getattr(game, 'problem', None), 'windows': getattr(game, 'count', None)}
    if getattr(game, 'hwnd', 0) and game.alive():
        facts.update(minimized=game.minimized(), offscreen=game.offscreen(), client='{}x{}'.format(*game.client_size()))
    return ''.join(f' {name}={value}' for name, value in facts.items() if value is not None)


def watch_game(rec, status=None, stop=None, source='steam', trace=lambda text: None):
    """status(code, game window size or None) is called on every window state change. trace: WatchLog.trace."""
    import gamewin
    status, stop = status or (lambda code, value: rec.log(status_text(code, value))), stop or threading.Event()
    game = gamewin.open_source(source)
    last = traced = None
    since, slowest = time.monotonic(), 0.0
    try:
        while not stop.is_set():
            found = game.alive() or game.find()
            taken = time.monotonic()
            img = game.capture() if found else None
            if stop.is_set():
                break
            took = time.monotonic() - taken
            if took > max(SLOW_PICTURE, 1.5 * slowest):
                slowest = took
                trace(f'picture took {took:.1f} s')
            if img is None and game.waiting():
                now = game.waiting(), None
            elif not game.alive():
                now = 'no_game', None
            elif img is None:
                now = 'hidden', None
            elif not vision.DraftVision.fits(img):
                now = 'bad_size', (img.shape[1], img.shape[0])
            else:
                now = 'ok', (img.shape[1], img.shape[0])
            if now != last:
                status(*now)
                last = now
            state = *now, getattr(game, 'problem', None)
            if state != traced:
                before = f' after {taken - since:.0f}s {traced[0]}' if traced else ''
                size = ' {}x{}'.format(*now[1]) if now[1] else ''
                trace(lambda: f'source {source}: {now[0]}{size}{before}{window_facts(game)}')
                since, traced = taken, state
            stop.wait(ACTIVE if rec.feed(taken, img) else IDLE)
    finally:
        game.close()


def watch_video(rec, path, stop=None, speed=None):
    """speed: playback multiplier over real time; None = as fast as possible."""
    stop, cap = stop or threading.Event(), cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    step, n, start = max(1, round(fps * ACTIVE)), 0, time.monotonic()
    if speed:
        rec.clock = lambda: (time.monotonic() - start) * speed
    while not stop.is_set() and cap.grab():
        if n % step == 0:
            if speed:
                stop.wait(max(0, start + n / fps / speed - time.monotonic()))
            rec.feed(n / fps, cap.retrieve()[1])
        n += 1
    cap.release()


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)
    ap = argparse.ArgumentParser()
    ap.add_argument('--video')
    ap.add_argument('--out', default=OUT)
    a = ap.parse_args()
    ctypes.windll.user32.SetProcessDPIAware()
    adviser = None
    if os.path.exists(advisor.MODEL):
        adviser = advisor.Advisor(owned=advisor.read_owned(art.hero_names()))
        print('\n'.join(advisor.lines(adviser, advisor.view(adviser, None))))
    else:
        print('No suggestions: data/model.npz is missing. Run: python stove.py, then python train.py')
    recorder = Recorder(a.out, adviser=adviser)
    try:
        watch_video(recorder, a.video) if a.video else watch_game(recorder)
    except KeyboardInterrupt:
        pass
    finally:
        recorder.close()
