"""Only reads pixels of the game window; never sends mouse or keyboard input."""
import os
import sys

_SHARED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared')
if _SHARED not in sys.path:
    sys.path.append(_SHARED)
SOURCES = ('steam', 'emulator')


class GameWindow:
    """Lazy wrapper over steam_window.GameWindow so importing app.py does not require pywin32."""

    def __init__(self):
        import steam_window

        self._win = steam_window.GameWindow()

    def __getattr__(self, name):
        return getattr(self._win, name)

    def capture(self):
        """BGR image at exact client size (no title bar); None if the capture fails."""
        return self._win.capture_client()

    def waiting(self):
        return 'read_window'

    def close(self):
        self._win.close()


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
        img = self._adb.capture_native()
        if img is None:
            minimized = self._adb.minimized()
            self.problem = 'minimized' if minimized else 'capture_failed'
            if not minimized:
                self.close()
            return None
        self.problem = None
        return img

    def waiting(self):
        return 'read_emu_adb_off' if self.problem == 'adb_off_bluestacks' else 'read_emu_wait'

    def close(self):
        self._connected = False
        if self._adb is not None:
            self._adb.close()
            self._adb = None


def open_source(name):
    return {'steam': GameWindow, 'emulator': BlueStacksWindow}[name]()
