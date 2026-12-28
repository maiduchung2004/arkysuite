"""Arena bindings for the existing Steam and BlueStacks game windows."""

from vision import BASE_W
from adb_game import detect_emulators
from base_layout import BaseEmuWindow
from steam_window import GameWindow


class SteamArena(GameWindow):
    def input_available(self):
        return self.alive() and not self.minimized() and not self.capture_blocked()

    def capture(self):
        if self.input_available() and self.content_width() >= BASE_W:
            return super().capture()
        return None


class BlueStacksArena(BaseEmuWindow):
    def input_available(self):
        return self.alive() and self.game_open()

    def capture(self):
        return self.capture_native()


def find_source(platform, adb_serial=''):
    if platform == 'steam':
        source = SteamArena()
        found = source.find() and source.count == 1
    elif platform == 'emulator':
        source = BlueStacksArena(serial=adb_serial.strip() or None)
        emulators = [item for item in detect_emulators() if item['name'] == 'BlueStacks']
        found = (bool(emulators) and source.find(emulators=emulators, require_known_owner=True)
                 and source.count == 1 and source.emulator == 'BlueStacks')
    else:
        raise ValueError('unknown Arena platform')
    if found and source.input_available():
        return source
    source.close()
    return None
