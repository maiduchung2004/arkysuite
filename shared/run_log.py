"""Run log of the PC tools: the writer the bots inherit and the view of the Log tab. Standard: specs/LOGS.md."""
import collections
import ctypes
import os
import re
import traceback
from datetime import datetime

TIMED_LINE = re.compile(r'\[?(\d\d:\d\d:\d\d)(?:\.\d{3})?\]? ')
DIGITS = re.compile(r'\d+(?:[.,]\d+)*')
HIDDEN_LEVELS = ('step', 'trace')
LEVEL_NAMES = {'win': 'BUY'}
STOP_FRAMES, STACK_FRAMES = 3, 15
FOLDERS = re.compile(r'(?<![A-Za-z])[A-Za-z]:(\\+|/)(?:[^\\/:*?"<>|\n]+\1)*')


def line(text, level='INFO', now=None):
    now = now or datetime.now()
    return f'{now:%H:%M:%S}.{now.microsecond // 1000:03d} [{level}] {" ".join(str(text).split())}\n'


def places(error, most=STACK_FRAMES):
    """'arb.py:863 act < arb.py:1340 _loop', innermost first, file names only."""
    frames = traceback.extract_tb(error.__traceback__)[-most:]
    return ' < '.join(f'{os.path.basename(f.filename)}:{f.lineno} {f.name}' for f in reversed(frames))


class RunLog:
    """Mixin. The bot sets `logfile` (path) and `on_log(line, level)`, which shows a line in the window."""
    warnings = errors = 0

    def _write_log(self, text, level='INFO', now=None):
        """Opens the file for each line: nothing is lost when the process is killed, and any thread may log."""
        try:
            with open(self.logfile, 'a', encoding='utf-8', errors='replace') as f:
                f.write(line(FOLDERS.sub('…/', str(text)), level, now))
        except OSError:
            pass

    def log(self, msg, level='info'):
        now = datetime.now()
        self.warnings += level == 'warn'
        self.errors += level == 'error'
        self._write_log(msg, LEVEL_NAMES.get(level, level.upper()), now)
        self.on_log(f'{now:%H:%M:%S} {msg}', level)

    def step(self, msg):
        self.log(msg, 'step')

    def trace(self, text):
        """`text` may be a function: use that for every line that computes something, so an error in it cannot change the run."""
        if callable(text):
            try:
                text = text()
            except Exception as e:
                text = f'trace failed: {type(e).__name__}'
        self._write_log(text, 'TRACE')

    def trace_window(self):
        win = getattr(self, 'win', None)
        hwnd = getattr(win, 'hwnd', 0)
        if isinstance(hwnd, int) and hwnd:
            self.trace(lambda: f'game window answers Windows: {"no" if ctypes.windll.user32.IsHungAppWindow(hwnd) else "yes"}')
        blocked_fn = getattr(win, 'capture_blocked', None)
        if callable(blocked_fn):
            self.trace(lambda: f'game window state: blocked={blocked_fn() or "none"}')

    def trace_stop(self, error):
        self.trace(lambda: f'stop at {places(error, STOP_FRAMES)}')
        self.trace_window()

    def trace_crash(self, error):
        self.trace(lambda: f'stack {type(error).__name__}: {error} | {places(error)}')

    def trace_end(self, result, code='', seconds=0, **totals):
        """The last line of the file. A file without it means the process died during the run."""
        self.trace(lambda: ' '.join([f'end: result={result}', f'code={code or "-"}', f'after={seconds:.0f}s',
                                     f'warnings={self.warnings}', f'errors={self.errors}']
                                    + [f'{name}={value}' for name, value in totals.items()]))


class LogView:
    """The Text box of the Log tab. `kept` holds the lines unfolded, for copying and for a report."""
    MOST_KEPT, MOST_SHOWN = 5000, 2000

    def __init__(self, box, levels):
        self.box, self.levels = box, levels
        self.kept = collections.deque(maxlen=self.MOST_KEPT)
        self._last = None

    def add(self, msg, level='info', tags=(), stamp=True):
        """`msg` may start with its time. `stamp=False`: a hint without a time, never folded."""
        if level in HIDDEN_LEVELS:
            return
        found = TIMED_LINE.match(msg) if stamp else None
        when, text = (found.group(1), msg[found.end():]) if found else (f'{datetime.now():%H:%M:%S}', msg)
        level = level if level in self.levels else 'info'
        self.kept.append(f'{when}  {text}' if stamp else text)
        key = DIGITS.sub('#', text) if stamp and level == 'info' and not tags and '\n' not in text else None
        at_end = self.box.yview()[1] >= 0.999
        self.box.configure(state='normal')
        times = 1
        if key and self._last and self._last[0] == key:
            times = self._last[1] + 1
            self.box.delete('end-2l linestart', 'end-1c')
        self._last = (key, times) if key else None
        if stamp:
            self.box.insert('end', when + '  ', 'time')
        self.box.insert('end', text + (f' ×{times}' if times > 1 else '') + '\n', (level, *tags))
        extra = int(self.box.index('end-1c').split('.')[0]) - 1 - self.MOST_SHOWN
        if extra > 0:
            self.box.delete('1.0', f'{extra + 1}.0')
        if at_end:
            self.box.see('end')
        self.box.configure(state='disabled')

    def text(self, lines=None):
        kept = list(self.kept)
        return '\n'.join(kept[-lines:] if lines else kept).strip()

    def clear(self):
        self.kept.clear()
        self._last = None
        self.box.configure(state='normal')
        self.box.delete('1.0', 'end')
        self.box.configure(state='disabled')
