"""Waits every PC tool shares: the values of specs/WAITS.md and the code that takes a picture, waits for the player or for
the server and recovers a frozen picture."""
import math
import time
from contextlib import contextmanager

from base_frame import BASE_H, BASE_W
from bot_base import FROZEN_WAIT, is_picture_frozen, recover_frozen_capture
from steam_window import connection_loading

ANSWER_WAIT = 2.5
TAPS = 3
UNKNOWN_WAIT = 60.0     # no known screen: covered, still or moving
CONNECTION_WAIT = 60.0
CONNECTION_TAP_EVERY = 5.0
SAME_LOSS = 15.0        # a connection message back within this time belongs to the same loss
STILL_WAIT = 30.0
POINTER_STILL = 1.0
POINTER_TIMEOUT = 10.0
MIN_CONTENT_W = 720
PICTURE_WAIT = 15.0
SPINNER_POLL = 0.25
BUTTON_GONE = 1.0       # a button missing for less time after a spinner was only under a fade
SLOW_CAPTURE_MS = 500.0
LONG_WAIT = 2.0


class RunWaits:
    """Mixin next to RunLog. The bot has `win`, `cfg.auto_restore`, `on_update`, `save_debug`, `_stop`, `_pause` and
    `_diag_buf`, and names its own `t`, `BotError`, `StopRequested` and `_restore_emulator(on_done)`."""
    paused = waiting = False
    pause_start = None
    paused_secs = spinner_secs = 0.0
    loss_since = None       # start of a lost connection that is not over yet, in loss_time()
    answer_from = blinks_since = -math.inf     # game_time(): the last spinner went away, the first one without a rest of ANSWER_WAIT s
    last_button, answer_late = None, False      # the last tap; a spinner turned since then and its button has not stood ANSWER_WAIT s
    _image, _picture_at = None, 0.0
    _tap_img = None
    _cursor, _cursor_moved = None, 0.0
    _slow_logged_at = 0.0

    @property
    def stopping(self):
        return self._stop.is_set()

    @property
    def _stop_event(self):
        """Set when the run has to end at the next picture."""
        return self._stop

    def check_stop(self):
        if self._stop_event.is_set():
            raise self.StopRequested()

    def request_pause(self):
        if not self._pause.is_set():
            self._pause.set()
            self.log(self.t('log_pause_requested'))

    def resume(self):
        self._pause.clear()

    @property
    def pause_requested(self):
        return self._pause.is_set()

    def elapsed(self):
        if self.started is None:
            return 0.0
        now = time.time()
        return now - self.started.timestamp() - self.paused_secs - (now - self.pause_start if self.pause_start else 0.0)

    def game_time(self, at=None):
        """The clock of every limit: it stands still while the player keeps the game away or the server spinner turns."""
        return (time.time() if at is None else at) - self.paused_secs - self.spinner_secs

    def loss_time(self, at=None):
        """The clock of a lost connection: the spinner belongs to it. `at`: a time of game_time()."""
        return (self.game_time() if at is None else at) + self.spinner_secs

    def waited(self, start, at=None):
        """Seconds of an answer wait. The server still answers under its spinner, so the wait starts again after it; a spinner
        that keeps coming back ends the run after UNKNOWN_WAIT s."""
        now = self.game_time() if at is None else at
        secs = now - max(start, self.answer_from)
        if secs < ANSWER_WAIT and now - max(start, self.blinks_since) >= UNKNOWN_WAIT:
            raise self.failure('err_unknown_screen', self._image, 'unknown_screen', secs=f'{UNKNOWN_WAIT:.0f}')
        self.answer_late &= secs < ANSWER_WAIT
        return secs

    def tapped_button(self, button):
        self.last_button, self.answer_late = button, False

    def wait_for(self, cond, timeout, start=None, look=None):
        start = self.game_time() if start is None else start
        while True:
            img = (look or self.grab)()
            if cond(img):
                return img
            if self.waited(start) > timeout:
                return None
            self.nap(0.1)

    def picture_for_tap(self, button, check, look=None):
        """The picture right before a tap. After a spinner the last button is tapped again only once it was in sight for a
        whole ANSWER_WAIT."""
        gone_since = None
        if self.answer_late and button == self.last_button:
            if self.game_time() - self.answer_from >= ANSWER_WAIT:
                self.blinks_since = self.game_time()
            self.answer_from = self.game_time()
        while True:
            self.wait_pointer()
            img = (look or self.grab)()
            if button != self.last_button or not self.answer_late or self.waited(-math.inf) >= ANSWER_WAIT:
                return img
            if check(img):
                gone_since = None
            else:
                self.answer_from = self.game_time()
                gone_since = gone_since or self.answer_from
                if self.answer_from - gone_since >= BUTTON_GONE:
                    return img
            self.nap(0.1)

    def failure(self, key, img=None, tag=None, **kw):
        """The error to raise; `tag` saves the stop picture."""
        text = self.t(key, **kw)
        return self.BotError(text + self.t('image', path=self.save_debug(img, tag)) if tag else text, key)

    def _waited(self, secs, what):
        if secs >= LONG_WAIT:
            self.trace(f'waited {secs:.1f} s for {what}')

    @contextmanager
    def player_time(self, state, what):
        """Counts neither as run time nor for any limit. `state`: the attribute the window shows."""
        setattr(self, state, True)
        self.pause_start = time.time()
        self.on_update(self)
        try:
            yield
        finally:
            self._waited(time.time() - self.pause_start, what)
            self.paused_secs += time.time() - self.pause_start
            setattr(self, state, False)
            self.pause_start = None
            self.on_update(self)

    def pause_point(self):
        if not self._pause.is_set() or self.stopping:
            return False
        self.log(self.t('log_paused'), 'warn')
        with self.player_time('paused', 'Resume'):
            while self._pause.is_set():
                self.check_stop()
                if self.stopping:
                    return True
                time.sleep(0.1)
        if not self.stopping:
            self.log(self.t('log_resumed'))
        return True

    def wait_restored(self):
        self.log(self.t('log_wait_minimized'), 'warn')
        with self.player_time('waiting', 'the game window to be restored'):
            while self.win.alive() and self.win.minimized():
                self.check_stop()
                time.sleep(0.2)
        self.log(self.t('log_restored'))
        self._stop_event.wait(1.0)

    def _window_text(self):
        def look(name):
            try:
                return getattr(self.win, name)()
            except Exception:
                return '?'
        return ' '.join(f'{name}={look(name)}' for name in ('minimized', 'offscreen', 'content_width') if hasattr(self.win, name))

    def _bring_back(self):
        if self.cfg.auto_restore:
            if getattr(self.win, 'via_adb', False):
                self._restore_emulator(lambda: self.log(self.t('log_auto_restored'), 'warn'))
            else:
                self.win.restore_no_focus()
                self._stop_event.wait(1.0)
                if not self.win.minimized():
                    self.log(self.t('log_auto_restored'), 'warn')
        if self.win.minimized():
            self.wait_restored()

    def picture(self, timeout=PICTURE_WAIT):
        deadline, missing_since = time.time() + timeout, None
        while True:
            self.check_stop()
            if not self.win.alive():
                raise self.failure('err_game_closed')
            if self.win.minimized():
                self._bring_back()
                deadline = time.time() + timeout
                continue
            at, started = time.time(), time.perf_counter()
            img = self.win.capture()
            took_ms = (time.perf_counter() - started) * 1000.0
            if took_ms > SLOW_CAPTURE_MS and time.monotonic() - self._slow_logged_at >= 5.0:
                self._slow_logged_at = time.monotonic()
                self.trace(f'[slow] capture={took_ms:.0f}ms')
            if img is not None:
                if missing_since is not None:
                    self.trace(f'picture back after {time.time() - missing_since:.1f} s')
                if self.win.content_width() < MIN_CONTENT_W:
                    self.trace(lambda: f'game too small: {self._window_text()} limit={MIN_CONTENT_W}')
                    raise self.failure('err_small', min=MIN_CONTENT_W, min_h=round(MIN_CONTENT_W * BASE_H / BASE_W))
                self._image, self._picture_at = img, at
                self._diag_buf.remember(img)
                return img
            if missing_since is None:
                missing_since = at
                self.trace(lambda: f'no picture: {self._window_text()}')
            if time.time() > deadline:
                self.trace(lambda: f'no picture for {time.time() - missing_since:.1f} s: {self._window_text()}')
                raise self.failure('err_no_capture')
            time.sleep(0.3)

    def holds_spinner(self):
        """False hands out the picture under the spinner: after the first Stop of a tool that finishes its step the run ends
        at a covered screen."""
        return not self.stopping

    def grab(self, timeout=PICTURE_WAIT):
        """The next picture without the server spinner. A spinner is how a lost connection starts: nothing is tapped and
        every limit stands still until it is gone, at most CONNECTION_WAIT s with the open loss it belongs to."""
        img, since = self.picture(timeout), None
        while connection_loading(img, img.shape[1]) and self.holds_spinner():
            now = time.time() - self.paused_secs
            if since is None:
                since, before = now, self.spinner_secs
                if self.game_time() - self.answer_from >= ANSWER_WAIT:
                    self.blinks_since = self.game_time()
                self.trace('spinner of the server in sight')
            self.spinner_secs = before + now - since
            lost = now - (since if self.loss_since is None else self.loss_since)
            if lost >= CONNECTION_WAIT:
                self.trace(f'spinner of the server for {now - since:.1f} s: the connection is lost for {lost:.1f} s')
                raise self.failure('err_connection', img, 'connection', secs=f'{CONNECTION_WAIT:.0f}')
            self._stop_event.wait(SPINNER_POLL)
            img = self.picture(timeout)
        if since is not None:
            self.spinner_secs = before + time.time() - self.paused_secs - since
            self.answer_from, self.answer_late = self.game_time(), True
            self.trace(f'spinner of the server gone after {self.spinner_secs - before:.1f} s')
        return img

    def wait_pointer(self):
        look = getattr(self.win, 'cursor_on_game', None)
        if look is None or getattr(self, 'adb', False):
            return
        since = time.time()

        def watch():
            pos = look()
            if pos != self._cursor:
                self._cursor, self._cursor_moved = pos, time.time()
        watch()
        while self._cursor is not None and time.time() - self._cursor_moved < POINTER_STILL:
            self.check_stop()
            if time.time() - since > POINTER_TIMEOUT:
                self.trace(f'waited {POINTER_TIMEOUT:g} s for the mouse to rest: still moving over the game, now at {self._cursor}')
                raise self.failure('err_pointer')
            time.sleep(0.03)
            watch()
        self._waited(time.time() - since, 'the mouse to rest')

    def nap(self, interval):
        """An ADB capture (0.15-0.45 s) already counts toward the wait; the Steam window sleeps the full `interval`."""
        if getattr(self, 'adb', False):
            interval -= getattr(self.win, 'last_capture_ms', 0.0) / 1000.0
        if interval > 0:
            self._stop_event.wait(interval)

    def _recover_if_frozen(self, what, recovered, grab=None):
        """('not_frozen', None) or ('resumed', the new picture); stops the run when the picture stays frozen."""
        frozen, _ = is_picture_frozen(self.win, self._tap_img, self._image)
        if not frozen:
            return 'not_frozen', None
        img = self._image
        if not recovered:
            resumed, img, _ = recover_frozen_capture(
                self.win, self._tap_img, self.cfg.auto_restore, grab or self.grab, self._stop_event.wait, self.game_time,
                self.trace, self.log, self.t('log_auto_woke'), what=what, check_stop=self.check_stop)
            if resumed:
                return 'resumed', img
        raise self.failure('err_picture_frozen', img, 'picture_frozen', secs=f'{FROZEN_WAIT:.0f}')
