"""Only reads pixels of the game window; never sends mouse or keyboard input."""
import json
import os
import queue
import subprocess
import sys
import threading
import time

_SHARED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared')
if _SHARED not in sys.path:
    sys.path.append(_SHARED)
import cv2                      # noqa: E402
import numpy as np              # noqa: E402
import win32gui                 # noqa: E402

import steam_window             # noqa: E402
from steam_window import TITLES     # noqa: E402,F401
from tracker import CLOCK_GAP, END_AFTER    # noqa: E402

FEED_VARIABLE = 'ARKYSUITE_IPHONE_FEED'
IPHONE_TRIM = 0
FEED_START_GAP = 1.0


class GameWindow(steam_window.GameWindow):
    def alive(self):
        return bool(self.hwnd) and bool(win32gui.IsWindow(self.hwnd))

    def capture(self):
        """BGR image at exact client size (no title bar); None if the capture fails."""
        return self.capture_client()

    def waiting(self):
        return None

    def close(self):
        pass


class BlueStacksWindow:
    """BlueStacks capture over ADB: reads pixels only, never sends mouse or keyboard input."""

    def __init__(self):
        self._adb = None
        self._connected = False
        self.problem = None

    def find(self) -> bool:
        import adb_game

        emulators = [e for e in adb_game.detect_emulators() if e.get('name') == 'BlueStacks']
        if not emulators:
            self.close()
            self.problem = 'adb_no_emulator'
            return False
        if self._adb is None:
            self._adb = adb_game.AdbGame()
        ok = bool(self._adb.find(emulators=emulators, require_known_owner=True))
        self._connected = ok
        self.problem = None if ok else (self._adb.problem or 'adb_no_device')
        return ok

    def alive(self) -> bool:
        return bool(self._connected and self._adb is not None and self._adb.alive())

    def capture(self):
        """BGR image at the emulator's native resolution; None if the capture fails."""
        if not self.alive():
            return None
        img = self._adb.capture_raw()
        if img is None:
            minimized = self._adb.minimized()
            self.problem = 'minimized' if minimized else 'capture_failed'
            if not minimized:
                self.close()
            return None
        self.problem = None
        return img

    def waiting(self):
        return 'emu_adb_off' if self.problem == 'adb_off_bluestacks' else 'emu_wait'

    def close(self):
        self._connected = False
        if self._adb is not None:
            self._adb.close()
            self._adb = None


def trimmed(img, units):
    cut = round(units * img.shape[0] / 540)
    return img[:, cut:img.shape[1] - cut] if cut else img


def iphone_feed():
    script = os.environ.get(FEED_VARIABLE)
    if not script or getattr(sys, 'frozen', False) or not os.path.isfile(script):
        return None
    python = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(script))), '.venv-ios', 'Scripts', 'python.exe')
    return [python, script] if os.path.isfile(python) else None


class IPhoneScreen:
    def __init__(self, command=None):
        self._command = command or iphone_feed()
        self._feed = None
        self._answers = None
        self._heard = 0.0
        self._started = -FEED_START_GAP
        self._ready = False
        self.problem = None

    def find(self):
        if self._feed is None and not self._start():
            return False
        while not self._ready:
            try:
                head = self._answers.get_nowait()[0]
            except queue.Empty:
                break
            if head is None:
                self.close()
                return False
            self._note(head)
        if not self._ready and time.monotonic() - self._heard > END_AFTER:
            self.close()
        return self.alive()

    def alive(self):
        return self._ready and self._feed is not None and self._feed.poll() is None

    def capture(self):
        if not self.alive():
            return None
        try:
            self._feed.stdin.write(b'shot\n')
            self._feed.stdin.flush()
            head, body = self._answers.get(timeout=CLOCK_GAP)
        except (OSError, queue.Empty):
            head, body = None, b''
        if head is None:
            self.close()
            return None
        self._note(head)
        img = cv2.imdecode(np.frombuffer(body, np.uint8), cv2.IMREAD_COLOR) if body else None
        return None if img is None else trimmed(img, IPHONE_TRIM)

    def waiting(self):
        return 'iphone_setup' if self.problem == 'no_service' else 'iphone_wait'

    def close(self):
        feed, self._feed, self._ready = self._feed, None, False
        if feed is None:
            return
        try:
            feed.stdin.write(b'end\n')
            feed.stdin.close()
        except OSError:
            pass
        try:
            feed.wait(CLOCK_GAP)
        except subprocess.TimeoutExpired:
            feed.kill()
            feed.wait()

    def _start(self):
        now = time.monotonic()
        if self._command is None or now - self._started < FEED_START_GAP:
            return False
        self._started = now
        try:
            self._feed = subprocess.Popen(self._command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                          creationflags=subprocess.CREATE_NO_WINDOW)
        except OSError:
            return False
        self._answers, self._heard = queue.Queue(), now
        threading.Thread(target=self._listen, args=(self._feed.stdout, self._answers), daemon=True).start()
        return True

    @staticmethod
    def _listen(stream, answers):
        with stream:
            while line := stream.readline():
                try:
                    head = json.loads(line)
                    size = int(head.get('size', 0))
                except (ValueError, TypeError, AttributeError):
                    break
                body = stream.read(size) if size > 0 else b''
                if len(body) != max(size, 0):
                    break
                answers.put((head, body))
        answers.put((None, b''))

    def _note(self, head):
        self._heard = time.monotonic()
        self._ready = head.get('ok') is True
        self.problem = None if self._ready else head.get('problem')


def source_names():
    return ('steam', 'emulator', 'iphone') if iphone_feed() else ('steam', 'emulator')


def open_source(name):
    return {'steam': GameWindow, 'emulator': BlueStacksWindow, 'iphone': IPhoneScreen}[name]()
