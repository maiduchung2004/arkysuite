"""Standard library only."""
import ctypes


def detect():
    try:
        return 'vi' if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x2A else 'en'
    except Exception:
        return 'en'


class Lang:
    """`strings`: {key: {'en': ..., 'vi': ...}}; `languages`: {code: name}; unknown codes fall back to 'en'."""

    def __init__(self, strings, languages, code='en'):
        self.strings, self.languages, self.code = strings, languages, code

    def set_language(self, code):
        self.code = code if code in self.languages else 'en'

    def get_language(self):
        return self.code

    def t(self, key, **kw):
        text = self.strings[key][self.code]
        return text.format(**kw) if kw else text
