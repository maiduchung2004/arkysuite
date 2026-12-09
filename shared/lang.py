"""Bộ máy chữ hai ngôn ngữ chung cho cửa sổ chung và các tool: detect() đoán ngôn ngữ mặc định theo Windows, Lang giữ
ngôn ngữ đang chọn và tra chữ trong bảng STRINGS của từng tool ({khoá: {'en': ..., 'vi': ...}}). Chỉ dùng thư viện có sẵn."""
import ctypes


def detect():
    """Ngôn ngữ mặc định theo ngôn ngữ giao diện Windows: tiếng Việt -> 'vi', còn lại -> 'en'."""
    try:
        return 'vi' if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x2A else 'en'
    except Exception:
        return 'en'


class Lang:
    """t('key', tham_số=...) -> chữ theo ngôn ngữ đang chọn. `strings`: bảng chữ của tool, `languages`: {mã: tên} các
    ngôn ngữ có; mã lạ -> 'en'. Một tool dùng:
        _lang = Lang(STRINGS, LANGUAGES)
        t, set_language, get_language = _lang.t, _lang.set_language, _lang.get_language"""

    def __init__(self, strings, languages, code='en'):
        self.strings, self.languages, self.code = strings, languages, code

    def set_language(self, code):
        self.code = code if code in self.languages else 'en'

    def get_language(self):
        return self.code

    def t(self, key, **kw):
        text = self.strings[key][self.code]
        return text.format(**kw) if kw else text
