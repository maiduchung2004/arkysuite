"""Báo lỗi (Report a problem) và Góp ý (Send feedback) chung cho cả Arkysuite: hai nút ở góc mọi tool (IconBar), hai mục
trong menu dưới Arky và lời mời báo lỗi sau một lỗi bất ngờ đều mở cùng một cửa sổ ở đây.

Cửa sổ cho người chơi xem trước phần thông tin kỹ thuật (đã thay tên người dùng Windows, tên máy, thư mục... bằng <…>), chép
nó vào clipboard rồi mở trình duyệt ở form báo lỗi của GitHub (điền sẵn) hoặc ở trang báo lỗi trên website (trang đó chuyển
tiếp tới form gửi riêng). Arkysuite không tự gửi gì, không giữ khoá bí mật nào, không gọi API nào: người chơi tự bấm gửi
trên trình duyệt.

Chỉ dùng thư viện có sẵn của Python và tkinter (cửa sổ chung chạy không có cv2 / numpy), nên không nạp ui_style; nút, ô tích
và thanh cuộn ở đây là widget tk thường, tô theo bảng màu của tool (Skin.colors) hoặc của cửa sổ chung (hub.PALETTES).

ctx (mỗi tool và cửa sổ chung tự dựng, một dict):
    'tool': tên hiện ra ('Secret Shop'), 'key': khoá thư mục ('secret-shop'), 'version': số phiên bản, 'data': thư mục dữ
    liệu của tool (file báo lỗi nằm ở <data>/reports); các hàm: 'details' -> [(nhãn, giá trị)] (nhãn tiếng Anh),
    'last_error' -> chữ của lỗi gần nhất hoặc '', 'log_tail' -> các dòng log cuối hoặc '', 'make_file' (pictures) ->
    [(tên trong zip, đường dẫn, là chữ?)] hoặc None (không có phần file), 'pictures': 'game' / 'drafts' / None (ô tích thêm
    ảnh), 'busy' -> tool đang tự bấm vào game?, 'busy_note' (không bắt buộc): True thì lúc busy hiện dòng file_busy (chỉ Secret Shop: file làm khi đang chạy thì thiếu phần tự kiểm tra), 'latest' -> bản mới nhất đã biết (latest_known) hoặc None, 'names' (không bắt
    buộc) -> các chữ phải che thành <player> (tên trong game, mã tài khoản)."""
import ctypes
import json
import os
import platform
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
import traceback
import unicodedata
import urllib.parse
import webbrowser
import zipfile
from ctypes import wintypes
from tkinter import font as tkfont
from tkinter import messagebox

import numfmt
import support

REPO_URL = support.REPO_URL
ISSUE_URL = REPO_URL + '/issues/new'
RELEASES_URL = REPO_URL + '/releases/latest'
REPORT_PAGE = 'https://maiduchung2004.github.io/arkysuite/report/'
MAX_LINK = 2000             # ký tự của cả đường dẫn: GitHub lỗi khi quá ~7 KB lúc chưa đăng nhập, Windows có thể cắt đường dẫn dài
MAX_ZIP = 9_000_000         # byte: form riêng (Tally, gói miễn phí) nhận file tới 10 MB, GitHub nhận zip tới 25 MB
KEEP_REPORTS = 5            # giữ 5 file báo lỗi mới nhất của mỗi tool
MAX_DETAILS = 1200          # ký tự của phần thông tin kỹ thuật (đi trong đường dẫn)
LOG_LINES, LOG_WIDTH = 30, 300      # số dòng log cuối chép vào clipboard, mỗi dòng tối đa bấy nhiêu ký tự
TEXT_LIMIT = 2_000_000      # byte cuối của mỗi file chữ (log) cho vào file báo lỗi
CUT_NOTE = '… (full details on the clipboard: Ctrl+V)'
# Thư mục chương trình: bản .exe là thư mục chứa Arkysuite.exe; chạy từ mã nguồn là thư mục e7-tools
APP_DIR = (os.path.dirname(sys.executable) if getattr(sys, 'frozen', False)
           else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_FOLDERS = ('Arkysuite', 'E7SecretShop')     # thư mục dữ liệu trong %LOCALAPPDATA% (E7SecretShop: Secret Shop đến 2.3.0)
COMMON_USERS = ('admin', 'administrator', 'user', 'public')     # tên người dùng Windows chung chung: chỉ che trong đường dẫn
FONT = 'Segoe UI'

TEXTS = {
    'title_bug': {'en': 'Report a problem', 'vi': 'Báo lỗi'},
    'title_idea': {'en': 'Send feedback', 'vi': 'Góp ý'},
    'intro_idea': {'en': 'Ideas, wishes and comments are welcome, in Vietnamese or English.',
                   'vi': 'Mọi ý tưởng, mong muốn hay nhận xét đều được đón nhận, viết bằng tiếng Việt hoặc tiếng Anh.'},
    'old_version': {'en': 'You have version {have}; version {latest} is out. Please update first: the problem may already be '
                          'fixed.',
                    'vi': 'Bạn đang dùng bản {have}, đã có bản {latest}. Hãy cập nhật trước: có thể lỗi đã được sửa.'},
    'download': {'en': 'Download', 'vi': 'Tải về'},
    'details_include': {'en': 'Include technical details', 'vi': 'Gửi kèm thông tin kỹ thuật'},
    'details_scrubbed': {'en': '(user and computer names hidden)', 'vi': '(đã che tên người dùng, tên máy)'},
    'details_show': {'en': 'Show ▸', 'vi': 'Xem ▸'},
    'details_hide': {'en': 'Hide ▾', 'vi': 'Ẩn ▾'},
    'file_title': {'en': 'Log file (optional)', 'vi': 'File log (không bắt buộc)'},
    'file_create': {'en': 'Create file', 'vi': 'Tạo file'},
    'file_pictures': {'en': 'Add game screenshots (they show player names), then press Create again',
                      'vi': 'Kèm ảnh chụp game (có tên người chơi), rồi bấm Tạo lại'},
    'file_drafts': {'en': 'Add recorded draft pictures (they show both players\' names), then press Create again',
                    'vi': 'Kèm ảnh lượt draft đã lưu (có tên hai người chơi), rồi bấm Tạo lại'},
    'file_done': {'en': 'File created ({size} MB). Attach it on the form.', 'vi': 'Đã tạo file ({size} MB). Đính kèm vào form.'},
    'file_again': {'en': 'Create again', 'vi': 'Tạo lại'},
    'file_show': {'en': 'Show in folder', 'vi': 'Mở thư mục chứa file'},
    'file_busy': {'en': 'A run is going: the file is made without the self-test.',
                  'vi': 'Tool đang chạy: file được tạo mà không có phần tự kiểm tra.'},
    'file_making': {'en': 'Creating the file…', 'vi': 'Đang tạo file…'},
    'file_failed': {'en': 'The file could not be created: {error}', 'vi': 'Không tạo được file: {error}'},
    'go_github': {'en': 'Continue on GitHub', 'vi': 'Tiếp tục trên GitHub'},
    'go_github_note': {'en': 'Public, needs a GitHub account', 'vi': 'Công khai, cần tài khoản GitHub'},
    'go_private': {'en': 'Send privately', 'vi': 'Gửi riêng'},
    'go_private_note': {'en': 'No account, only the developer reads it', 'vi': 'Không cần tài khoản, chỉ tác giả đọc'},
    'next_bug': {'en': 'Your browser is open. Write what happened, then press the send button at the bottom of the form. If '
                       'the technical details box is empty, press Ctrl+V.',
                 'vi': 'Trình duyệt đã mở. Viết chuyện đã xảy ra rồi bấm nút gửi ở cuối form. Nếu ô thông tin kỹ thuật trống, '
                       'bấm Ctrl+V.'},
    'next_idea': {'en': 'Your browser is open. Write your idea, then press the send button at the bottom of the form.',
                  'vi': 'Trình duyệt đã mở. Viết góp ý của bạn rồi bấm nút gửi ở cuối form.'},
    'next_file': {'en': 'Drag the report file into the form (Show in folder finds it).',
                  'vi': 'Kéo thả file báo lỗi vào form (Mở thư mục chứa file để tìm).'},
    'next_hidden': {'en': "If you don't see your browser, it may be behind the game window.",
                    'vi': 'Nếu không thấy trình duyệt, có thể nó đang nằm sau cửa sổ game.'},
    'thanks': {'en': 'Thank you! Every report and idea is read.', 'vi': 'Cảm ơn bạn! Mọi báo lỗi và góp ý đều được đọc.'},
    'open_again': {'en': 'Open the page again', 'vi': 'Mở lại trang'},
    'close': {'en': 'Close', 'vi': 'Đóng'},
    'no_browser': {'en': 'Your browser did not open. Copy this link into it:',
                   'vi': 'Không mở được trình duyệt. Hãy chép đường dẫn này vào trình duyệt:'},
    'copy_link': {'en': 'Copy link', 'vi': 'Chép đường dẫn'},
    'copy_details': {'en': 'Copy details', 'vi': 'Chép thông tin'},
    'next_paste_details': {'en': 'If the technical details box is empty, press Copy details, then Ctrl+V.',
                           'vi': 'Nếu ô thông tin kỹ thuật trống, bấm Chép thông tin rồi Ctrl+V.'},
    'ask_error': {'en': 'Something went wrong: {error}\n\nReport this problem? You see everything before it leaves your PC.',
                  'vi': 'Đã có lỗi: {error}\n\nBáo lỗi này? Bạn sẽ xem hết nội dung trước khi nó rời khỏi máy.'},
}

_windows = {}       # khoá tool -> cửa sổ báo lỗi đang mở (mỗi tool một cửa sổ)
_asked = set()      # khoá tool đã được mời báo lỗi sau một lỗi bất ngờ trong lần chạy này
_boxes = {}         # dữ liệu ảnh ô tích đã vẽ: (cỡ, màu...) -> chữ cho PhotoImage.put


def text(key, lang, **kw):
    """Chữ `key` theo ngôn ngữ ('en' / 'vi'; ngôn ngữ khác: tiếng Anh), điền {trường} nếu có."""
    out = TEXTS[key].get(lang, TEXTS[key]['en'])
    return out.format(**kw) if kw else out


# ------------------------------------------------------------ che thông tin cá nhân
def short_path(path):
    """Dạng 8.3 của đường dẫn (C:\\Users\\ADMINI~1), '' nếu không có (thư mục không tồn tại, ổ đĩa không tạo tên 8.3)."""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = ctypes.windll.kernel32.GetShortPathNameW(path, buf, len(buf))
        return buf.value if 0 < n < len(buf) else ''
    except (OSError, AttributeError, ctypes.ArgumentError, ValueError):
        return ''


def _json(s):
    """Cách JSON (ensure_ascii, mặc định của json.dumps) viết chuỗi s: chữ ngoài ASCII thành \\uXXXX."""
    return json.dumps(s)[1:-1]


def _plain(s):
    """Bỏ dấu tiếng Việt (Nguyễn -> Nguyen, đ -> d)."""
    s = s.replace('đ', 'd').replace('Đ', 'D')
    return ''.join(ch for ch in unicodedata.normalize('NFKD', s) if not unicodedata.combining(ch))


def _path_forms(path):
    """Mọi cách viết thư mục `path` hay gặp trong log / JSON / repr: như gốc, '/' thay '\\', '\\' đôi, dạng 8.3, chữ ngoài
    ASCII viết \\uXXXX (JSON), %xx của đường dẫn file:/// và của đường dẫn mã hoá hết (%5C, %2F)."""
    path = (path or '').rstrip('\\/')
    if len(path) < 3:
        return set()
    forms = set()
    for p in {path, short_path(path).rstrip('\\/')} - {''}:
        parts = re.split(r'[\\/]+', p)
        for sep in ('\\', '/', '\\\\'):
            forms.add(sep.join(parts))
            forms.add(sep.join(_json(x) for x in parts))
        forms.add(urllib.parse.quote('/'.join(parts), safe=':/'))
        for sep in ('\\', '/'):                     # mã hoá hết (quote(path, safe='')): C%3A%5CUsers%5C...
            forms.add(urllib.parse.quote(sep.join(parts), safe=''))
    return forms


def _alternation(forms):
    return '|'.join(re.escape(f) for f in sorted(forms, key=len, reverse=True))


def _path_rule(paths, marker):
    forms = set().union(*(_path_forms(p) for p in paths)) if paths else set()
    if not forms:
        return None
    # không che khi tên thư mục còn tiếp (C:\Users\An không được ăn vào C:\Users\Anna hay C:\Users\An.Nguyen)
    return re.compile(f'(?:{_alternation(forms)})(?![\\w.\\-~$])', re.IGNORECASE), marker


def _word_forms(values, plain=False):
    forms = set()
    for v in values:
        forms |= {v, _json(v), urllib.parse.quote(v)}
        if plain:
            forms.add(_plain(v))
    return forms


def _word_rule(values, marker, letters_only=False):
    """Chữ đứng riêng (không dính chữ cái / chữ số hai bên), không đụng tới dấu đã che (<user>, [Filtered], %USERPROFILE%).
    Đứng sát một %xx (chữ đã mã hoá: ...%5CNguy%E1%BB%85n%5C...) cũng là đứng riêng.
    letters_only: chỉ cần không dính chữ cái (dùng cho lần kiểm tra cuối: bắt cả 'minh2004')."""
    forms = {f for f in _word_forms(values, plain=letters_only) if f}
    if not forms:
        return None
    side = r'[^\W\d_]' if letters_only else r'[^\W_]'
    before = f'(?:(?<=%[0-9A-Fa-f]{{2}})|(?<!{side})(?<![<\\[%]))'
    after = f'(?:(?=%[0-9A-Fa-f]{{2}})|(?!{side})(?![>\\]%]))'
    return re.compile(f'{before}(?:{_alternation(forms)}){after}', re.IGNORECASE), marker


def _identity(names):
    """(tên người dùng, tên máy, tên người chơi) cần che, đã lọc: tên người dùng >= 3 ký tự và không phải tên chung chung
    (Administrator...), kể cả tên thư mục người dùng; tên máy >= 3 ký tự; tên người chơi / mã tài khoản >= 2 ký tự."""
    users = {os.environ.get('USERNAME', ''), os.path.basename((os.environ.get('USERPROFILE') or '').rstrip('\\/'))}
    users = sorted(u.strip() for u in users if len(u.strip()) >= 3 and u.strip().lower() not in COMMON_USERS)
    pc = (os.environ.get('COMPUTERNAME') or '').strip()
    players = sorted({str(n).strip() for n in names or () if len(str(n).strip()) >= 2})
    return users, ([pc] if len(pc) >= 3 else []), players


EMULATOR_SERIAL = re.compile(r'(?i)(?:emulator-\d+|(?:127(?:\.\d{1,3}){3}|localhost|\[::1\]):\d+)')
SERIAL_RULES = (    # số serial ADB đứng sau tên khoá, sau "adb -s", hoặc ở đầu dòng của "adb devices"
    re.compile(r'(?i)(\b(?:adb_?serial|serial(?:_?no|_?number)?|device_?(?:id|serial))["\']?\s*[:=]\s*["\']?)'
               r'([^\s"\',;)\]}<>]+)'),
    re.compile(r'(?i)((?:^|(?<=\s))-s\s+["\']?)([^\s"\'<>]+)'),
    re.compile(r'(?im)^(\s*)([^\s<>]+)(?=\t(?:device|offline|unauthorized|recovery|sideload|bootloader|host|no permissions)\b)'),
    re.compile(r"(?i)(\bdevice ')([^'\s]+)(')"),      # lỗi của chính adb: "adb: device 'R58M123ABC' not found"
)
# thư mục mạng \\TÊN-MÁY\... (cả dạng '\' đôi của repr / JSON): tên máy khác trong mạng nhà -> <host>
UNC_HOST = re.compile(r'''(?<![^\s"'(\[=,;])(\\\\(?:\\\\)?)(?![<.?\\])[^\\/\s"'<>|:*?]+''')
# thư mục OneDrive của trường / công ty: "OneDrive - Trường THPT Lê Lợi" -> "OneDrive - <org>"
ONEDRIVE_ORG = re.compile(r'''(?i)(\bOneDrive - )(?!<)(?:\\u[0-9a-fA-F]{4}|[^\\/\r\n"'<>|:*?])+''')
WIRELESS_ADB = re.compile(r'(?i)\badb-[A-Za-z0-9]+-[A-Za-z0-9]+(?:\._adb-tls-(?:connect|pairing)\._tcp\.?)?')
SECRET_KEY = r'(?:[a-z0-9]+[_-])?key|[a-z0-9_.-]*?(?:secret|passw(?:or)?d|pwd|token)'
SECRET_VALUE = r'(?!\[Filtered\]|<)("[^"]*"|\'[^\']*\'|[^\s,;&}\]]+)'
NETWORK_RULES = (
    (re.compile(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'), '<email>'),
    (re.compile(r'(?<![\w.])(?!127\.)(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)'
                r'(?!\w|\.\d)'), '<ip>'),
    (re.compile(r'(?<![\w:-])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![\w:-])'), '<mac>'),
    (re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})'), '[Filtered]'),
    (re.compile(r'(?i)\b(bearer\s+)(?!\[Filtered\])[A-Za-z0-9._~+/=-]{8,}'), r'\1[Filtered]'),
    (re.compile(rf'(?i)\b({SECRET_KEY})(\s*=\s*){SECRET_VALUE}'), r'\1\2[Filtered]'),         # key=..., token=...
    (re.compile(rf'(?i)(["\'])({SECRET_KEY})\1(\s*:\s*){SECRET_VALUE}'), r'\1\2\1\3[Filtered]'),    # "token": "..."
    (re.compile(r'(?i)\b([a-z0-9_.-]*?(?:secret|passw(?:or)?d|pwd|token))(\s*:\s*)(?!\[Filtered\]|<)([^\s,;&}\]]+)'),
     r'\1\2[Filtered]'),                                                                           # password: ...
)
MENTION = re.compile(r'(?<![\w.])@(?=[A-Za-z0-9-])')
OTHER_USERS = re.compile(r'(?i)([\\/]{1,2})(Users)([\\/]{1,2})(?!(?:Public|Default|Default User|All Users)'
                         r'(?![^\\/\r\n"\'<>|:*?]))[^\\/\r\n"\'<>|:*?]+')


def _device(match):
    value = match.group(2)
    # nhóm 3 (nếu có: dấu ' đóng của "device '...'") giữ nguyên
    return (match.group(1) + (value if EMULATOR_SERIAL.fullmatch(value) else '<device>')
            + ''.join(g or '' for g in match.groups()[2:]))


def scrub(text, names=()):
    """Che thông tin cá nhân trong chữ trước khi người chơi gửi đi (log, lỗi, cài đặt), theo thứ tự:
    a) thư mục chương trình -> <Arkysuite>, thư mục dữ liệu (%LOCALAPPDATA%\\Arkysuite, \\E7SecretShop) -> <data>;
    b) thư mục người dùng (USERPROFILE) -> %USERPROFILE%, mọi cách viết (xem _path_forms), không phân biệt hoa thường;
    c) thư mục của người dùng khác \\Users\\<tên> -> \\Users\\<user>; tên máy của thư mục mạng \\\\<tên> -> \\\\<host>;
       tên trường / công ty của thư mục "OneDrive - <tên>" -> <org>;
    d) tên máy -> <pc>; tên người dùng Windows (đứng riêng, >= 3 ký tự, không phải admin / administrator / user / public)
       -> <user>;
    e) mỗi chữ trong `names` (tên trong game, mã tài khoản) -> <player>; số serial ADB không phải giả lập -> <device> (sau
       tên khoá, sau "adb -s", trong "adb devices" và trong lỗi "device '...' not found" của adb);
    f) e-mail -> <email>, IPv4 (trừ 127.x) -> <ip>, địa chỉ MAC -> <mac>, mã bí mật (token GitHub, Bearer, key= / secret= /
       password= / token=) -> [Filtered];
    g) @tên -> @ + dấu cách không bề rộng + tên (GitHub không báo cho ai);
    h) dòng nào còn tên người dùng / tên máy / tên trong `names` (kể cả viết không dấu) -> [line removed].
    Chạy lại trên chữ đã che không đổi gì thêm."""
    if not text:
        return text
    local = os.environ.get('LOCALAPPDATA') or ''
    users, pcs, players = _identity(names)
    rules = [_path_rule([APP_DIR], '<Arkysuite>'),
             _path_rule([os.path.join(local, d) for d in DATA_FOLDERS] if local else [], '<data>'),
             _path_rule([os.environ.get('USERPROFILE') or ''], '%USERPROFILE%'),
             (OTHER_USERS, r'\1\2\3<user>'), (UNC_HOST, r'\1<host>'), (ONEDRIVE_ORG, r'\1<org>'),
             _word_rule(pcs, '<pc>'), _word_rule(users, '<user>'), _word_rule(players, '<player>')]
    for rule in rules:
        if rule:
            pattern, marker = rule
            text = pattern.sub(marker if '\\' in marker else (lambda m, s=marker: s), text)
    for pattern in SERIAL_RULES:
        text = pattern.sub(_device, text)
    text = WIRELESS_ADB.sub('<device>', text)
    for pattern, marker in NETWORK_RULES:
        text = pattern.sub(marker, text)
    text = MENTION.sub('@\u200b', text)
    leak = _word_rule(users + pcs + players, '', letters_only=True)
    if leak:
        text = '\n'.join('[line removed]' if leak[0].search(line) else line for line in text.split('\n'))
    return text


def settings_text(settings, keys, choices=None):
    """Cài đặt cho báo lỗi, mỗi khoá trong `keys` một dòng "khoá: giá trị". Chỉ hiện giá trị đúng / sai, số, hoặc một lựa chọn
    đã biết (choices: khoá -> các giá trị được phép); chữ khác (có thể là tên, đường dẫn) -> <text>; thiếu khoá -> (not set)."""
    choices, settings = choices or {}, settings if isinstance(settings, dict) else {}
    lines = []
    for key in keys:
        if key not in settings:
            lines.append(f'{key}: (not set)')
            continue
        value = settings[key]
        if isinstance(value, bool) or (isinstance(value, (int, float)) and value == value):
            shown = json.dumps(value)
        elif isinstance(value, (str, int, float)) and key in choices and value in choices[key]:
            shown = str(value)
        else:
            shown = '<text>'
        lines.append(f'{key}: {shown}')
    return '\n'.join(lines)


def latest_known():
    """Bản mới nhất mà cửa sổ chung đã hỏi được ('latest' trong %LOCALAPPDATA%\\Arkysuite\\settings.json), không hỏi mạng.
    None nếu không có / không đọc được."""
    try:
        with open(os.path.join(os.environ['LOCALAPPDATA'], 'Arkysuite', 'settings.json'), encoding='utf-8') as f:
            latest = json.load(f).get('latest')
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        return None
    return latest if version_tuple(latest) else None


def version_tuple(value):
    """'v2.10.0' -> (2, 10, 0), để so sánh hai phiên bản; không phải số phiên bản -> (). Dùng chung với hub.py."""
    m = re.fullmatch(r'[vV]?(\d+(?:\.\d+)*)', value) if isinstance(value, str) else None
    return tuple(int(n) for n in m.group(1).split('.')) if m else ()


# ------------------------------------------------------------ nội dung báo lỗi
def _call(ctx, key, default=None):
    """Gọi hàm ctx[key] của tool; thiếu hàm hoặc hàm lỗi -> default (cửa sổ báo lỗi không được tự gây lỗi)."""
    fn = ctx.get(key)
    if not callable(fn):
        return default
    try:
        return fn()
    except Exception:
        return default


def _names(ctx):
    got = _call(ctx, 'names', ()) or ()
    return [str(n) for n in (got if isinstance(got, (list, tuple, set)) else list(got)) if str(n).strip()]


def _last_error(ctx):
    return str(_call(ctx, 'last_error', '') or '').strip()


def _elevated():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (OSError, AttributeError):
        return False


def _scale():
    """Tỉ lệ phóng màn hình (1.5 = 150 %): của cửa sổ Tk đang mở (chỉ hỏi Tk ở luồng chính), không có thì của Windows."""
    root = getattr(tk, '_default_root', None)
    if root is not None and threading.current_thread() is threading.main_thread():
        try:
            return root.winfo_fpixels('1i') / 96
        except tk.TclError:
            pass
    try:
        return ctypes.windll.user32.GetDpiForSystem() / 96
    except (OSError, AttributeError):
        return None


def _system():
    try:
        name = f'{platform.platform()} {platform.win32_edition() or ""}'.strip()
    except Exception:
        name = 'unknown'
    scale = _scale()
    return ' · '.join([f'Windows: {name}'] + ([f'scale {numfmt.percent(scale)}'] if scale else [])
                      + [f'administrator: {"yes" if _elevated() else "no"}'])


def _cut(line, limit):
    return line if len(line) <= limit else line[:limit - 1].rstrip() + '…'


def intro_line(ctx, lang):
    """Dòng đầu của phần thông tin kỹ thuật: phiên bản, kiểu cài, tool, ngôn ngữ (chép vào clipboard khi bỏ tích)."""
    where = 'installed' if getattr(sys, 'frozen', False) else 'from source'
    return f"Arkysuite {ctx.get('version', '?')} ({where}) · {ctx.get('tool', 'Arkysuite')} · language {lang}"


def details_text(ctx, lang):
    """Phần thông tin kỹ thuật bằng tiếng Anh, đã che, tối đa MAX_DETAILS ký tự (đi cùng đường dẫn tới form):
    phiên bản, Windows, các dòng riêng của tool (ctx['details']), lỗi gần nhất."""
    names = _names(ctx)
    lines = [intro_line(ctx, lang), _system()]
    try:
        for label, value in (ctx['details']() if callable(ctx.get('details')) else []) or []:
            lines.append(_cut(f'{label}: {value}', 200))
    except Exception as e:
        lines.append(f'Details: not available ({type(e).__name__})')
    head = scrub('\n'.join(lines), names)
    if len(head) > MAX_DETAILS - 40:
        head = _cut(head, MAX_DETAILS - 40)
    tail = 'Last error: ' + (scrub(_last_error(ctx), names) or 'none')
    return head + '\n' + _cut(tail, MAX_DETAILS - len(head) - 1)


def _log_tail(value):
    lines = str(value or '').splitlines()[-LOG_LINES:]
    return '\n'.join(_cut(line, LOG_WIDTH) for line in lines)


def _full(ctx, details):
    """Chữ chép vào clipboard / details.txt: `details` + các dòng log cuối + toàn bộ lỗi gần nhất, đã che."""
    error = _last_error(ctx)
    parts = [details, '', 'Last log lines:', _log_tail(_call(ctx, 'log_tail', '')) or 'none']
    if error:
        parts += ['', 'Full last error:', error]
    return scrub('\n'.join(parts), _names(ctx))


def full_text(ctx, lang):
    return _full(ctx, details_text(ctx, lang))


# ------------------------------------------------------------ giúp các tool dựng ctx (log, lỗi gần nhất) và lưu file
def log_tail(path, lines=LOG_LINES, size=64_000):
    """Các dòng cuối của một file log (chỉ đọc `size` byte cuối), '' nếu chưa có hoặc không đọc được. Log là UTF-8;
    log ghi trước bản 2.4 theo bảng mã ANSI của Windows ('mbcs'): không đọc được bằng UTF-8 thì đọc theo bảng mã đó, để
    tên người dùng có dấu (C:\\Users\\Hoàng) vẫn đúng chữ (scrub mới che được)."""
    try:
        with open(path, 'rb') as f:
            start = max(0, f.seek(0, 2) - size)
            f.seek(start)
            data = f.read()
    except OSError:
        return ''
    if start:                                       # dòng đầu bị cắt (có thể giữa một chữ nhiều byte): bỏ
        data = data[data.find(b'\n') + 1:]
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        text = data.decode('mbcs', errors='replace')
    return '\n'.join(text.splitlines()[-lines:])


def short_error(error):
    """Lỗi gọn cho báo lỗi: loại lỗi và lời báo trước (phần thông tin kỹ thuật bị cắt từ cuối thì vẫn còn), rồi 3 khung gọi
    trong cùng, không có giá trị biến. '' nếu `error` không phải ngoại lệ."""
    if not isinstance(error, BaseException):
        return ''
    head = ''.join(traceback.format_exception_only(type(error), error)).strip()
    frames = traceback.format_list(traceback.extract_tb(error.__traceback__)[-3:])
    return '\n'.join([head] + [frame.rstrip() for frame in frames])


def error_text(exc, val, tb):
    """Như short_error nhưng nhận (loại, giá trị, traceback) của report_callback_exception / sys.excepthook: dòng
    "loại lỗi: lời nhắn" rồi 3 khung gọi cuối (scrub che đường dẫn trước khi gửi)."""
    return (''.join(traceback.format_exception_only(exc, val))
            + ''.join(traceback.format_list(traceback.extract_tb(tb)[-3:]))).rstrip()


def write_json(path, obj, indent=1):
    """Ghi JSON an toàn: ghi ra <path>.part rồi thay file cũ (tắt ngang giữa chừng không làm hỏng file). Tạo thư mục nếu thiếu."""
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path + '.part', 'w', encoding='utf-8') as f:
        json.dump(obj, f, indent=indent)
    os.replace(path + '.part', path)


def _q(value):
    return urllib.parse.quote(str(value), safe='')


def _link(base, params, env=None):
    """base + các tham số đã mã hoá; `env` (thông tin kỹ thuật) đi cuối, bị cắt cho cả đường dẫn <= MAX_LINK ký tự, đoạn cắt
    kết thúc bằng CUT_NOTE (phần đầy đủ nằm trong clipboard)."""
    url = base + '&'.join(f'{k}={_q(v)}' for k, v in params)
    if not env:
        return url
    full = f'{url}&env={_q(env)}'
    if len(full) <= MAX_LINK:
        return full
    room = MAX_LINK - len(url) - len('&env=') - len(_q('\n' + CUT_NOTE))
    lo, hi = 0, len(env)
    while lo < hi:                                  # đoạn đầu dài nhất của env còn vừa (chữ tiếng Việt dài gấp ~9 khi mã hoá)
        mid = (lo + hi + 1) // 2
        if len(_q(env[:mid])) <= room:
            lo = mid
        else:
            hi = mid - 1
    return f'{url}&env={_q(env[:lo].rstrip() + chr(10) + CUT_NOTE)}'


def github_link(kind, ctx, details=None):
    """Form báo lỗi (bug.yml) / góp ý (idea.yml) trên GitHub, điền sẵn tool, phiên bản và (báo lỗi) thông tin kỹ thuật.
    Không bao giờ có labels / assignees (người không có quyền ghi sẽ gặp trang 404)."""
    tool, version = ctx.get('tool', 'Arkysuite'), ctx.get('version', '')
    if kind == 'idea':
        return _link(ISSUE_URL + '?', [('template', 'idea.yml'), ('title', '[Feedback] '), ('tool', tool),
                                       ('version', version)])
    return _link(ISSUE_URL + '?', [('template', 'bug.yml'), ('title', f'[{tool}] '), ('tool', tool), ('version', version)],
                 details)


def private_link(kind, ctx, details=None, lang='en'):
    """Trang báo lỗi trên website (chuyển tiếp tới form gửi riêng). Mọi thứ nằm sau dấu #, nên không tới máy chủ website."""
    kind = 'idea' if kind == 'idea' else 'bug'
    return _link(REPORT_PAGE + '#', [('go', 'private'), ('kind', kind), ('tool', ctx.get('tool', 'Arkysuite')),
                                     ('version', ctx.get('version', '')), ('lang', 'vi' if lang == 'vi' else 'en')],
                 None if kind == 'idea' else details)


def explorer():
    """Đường dẫn đầy đủ của explorer.exe trong thư mục Windows (%SystemRoot%): gọi tên trần thì Windows tìm trong thư mục
    chương trình và thư mục hiện tại trước, nơi một explorer.exe lạ có thể chạy với quyền quản trị."""
    return os.path.join(os.environ.get('SystemRoot') or 'C:\\Windows', 'explorer.exe')


def open_link(url):
    """Mở `url` trên trình duyệt; False nếu không mở được (cửa sổ khi đó hiện đường dẫn để chép tay). Tool đang chạy quyền
    quản trị thì nhờ Explorer mở: trình duyệt chạy với quyền thường như mọi khi."""
    try:
        if _elevated():
            subprocess.Popen([explorer(), url])
            return True
        return bool(webbrowser.open(url))
    except Exception:
        return False


def copy_text(widget, value):
    """Chép `value` vào clipboard của Windows (test thay hàm này để không đụng clipboard thật)."""
    widget.clipboard_clear()
    widget.clipboard_append(value)


def reveal(path):
    """Mở File Explorer và chọn sẵn file `path`."""
    try:
        subprocess.Popen(f'"{explorer()}" /select,"{os.path.normpath(path)}"')
    except OSError:
        pass


def _read_text(path):
    """Chữ của file (TEXT_LIMIT byte cuối), None nếu không đọc được."""
    try:
        with open(path, 'rb') as f:
            size = f.seek(0, 2)
            f.seek(max(0, size - TEXT_LIMIT))
            data = f.read()
    except OSError:
        return None
    out = data.decode('utf-8', errors='replace')
    return '[earlier lines cut]\n' + out.split('\n', 1)[-1] if size > TEXT_LIMIT else out


def make_zip(ctx, pictures, lang='en', details=None):
    """File báo lỗi <data>/reports/Arkysuite-<key>-report-<YYYYmmdd-HHMMSS>.zip: details.txt (`details`, mặc định full_text),
    các file của ctx['make_file'](pictures): file chữ đã che (scrub), ảnh chỉ khi tích `pictures`, mới trước, tới khi zip đủ
    MAX_ZIP. Giữ KEEP_REPORTS file mới nhất của tool. Chạy ở luồng riêng được (không gọi Tk). Trả về đường dẫn file zip."""
    folder = os.path.join(ctx['data'], 'reports')
    os.makedirs(folder, exist_ok=True)
    prefix = f"Arkysuite-{ctx['key']}-report-"
    path = os.path.join(folder, f'{prefix}{time.strftime("%Y%m%d-%H%M%S")}.zip')
    names = _names(ctx)
    files = list(ctx['make_file'](pictures) or []) if callable(ctx.get('make_file')) else []
    key = ctx.get('key')
    if key and key != 'hub':
        hub_logs = os.path.join(os.path.dirname(os.path.abspath(ctx['data'])), 'logs')
        if os.path.isdir(hub_logs):
            for name in ('hub.log', f'{key}.log', f'{key}.prev.log'):
                src = os.path.join(hub_logs, name)
                if os.path.isfile(src) and os.path.getsize(src) > 0:
                    files.append((f'logs/hub/{name}', src, True))
    shots = [(arc, src) for arc, src, is_text in files if not is_text and pictures and os.path.isfile(src)]
    shots.sort(key=lambda item: os.path.getmtime(item[1]), reverse=True)
    part, done = path + '.part', {'details.txt'}
    with zipfile.ZipFile(part, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('details.txt', details if details is not None else full_text(ctx, lang))
        for arc, src, is_text in files:
            value = _read_text(src) if is_text and arc not in done else None
            if value is not None:
                z.writestr(arc, scrub(value, names))
                done.add(arc)
        for arc, src in shots:
            if arc in done:
                continue
            # cỡ zip nếu thêm ảnh này: phần đã ghi + mục lục (46 byte + tên mỗi file) + phần ghi của ảnh (30 byte + tên + ảnh)
            used = z.fp.tell() + sum(46 + len(i.filename.encode()) for i in z.infolist()) + 22
            if used + 76 + 2 * len(arc.encode()) + os.path.getsize(src) > MAX_ZIP:
                break
            z.write(src, arc, zipfile.ZIP_STORED)          # ảnh đã nén sẵn
            done.add(arc)
    os.replace(part, path)
    try:
        own = sorted(n for n in os.listdir(folder) if n.startswith(prefix) and n.endswith(('.zip', '.zip.part')))
    except OSError:
        own = []
    zips = [n for n in own if n.endswith('.zip')]
    for name in [n for n in own if n.endswith('.part')] + zips[:max(0, len(zips) - KEEP_REPORTS)]:
        try:
            os.remove(os.path.join(folder, name))
        except OSError:
            pass
    return path


# ------------------------------------------------------------ cửa sổ
def rgb(color):
    color = color.lstrip('#')
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    """Màu giữa a và b (t = 0 -> a, 1 -> b)."""
    return '#' + ''.join(f'{round(x + (y - x) * t):02x}' for x, y in zip(rgb(a), rgb(b)))


def _dark(colors):
    r, g, b = rgb(colors['bg'])
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255 < 0.5


def title_bar(win, colors):
    """Thanh tiêu đề tối / sáng (Windows 10 2004+; tối khi nền colors['bg'] tối), cùng màu nền cửa sổ (Windows 11); không hỗ
    trợ thì bỏ qua. Bản duy nhất: ui_style.dark_title_bar và cửa sổ chung (hub.py) cũng gọi hàm này."""
    try:
        win.update_idletasks()
        hwnd, value = ctypes.windll.user32.GetParent(win.winfo_id()), ctypes.c_int(int(_dark(colors)))
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
        r, g, b = rgb(colors['bg'])
        value = ctypes.c_int(r | g << 8 | b << 16)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(value), ctypes.sizeof(value))   # DWMWA_CAPTION_COLOR
        ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x37)     # chỉ vẽ lại khung, không lấy focus
    except (OSError, AttributeError):
        pass


def _box_data(size, on, fill, edge, mark, bg, bw):
    """Ảnh ô tích size x size (chữ cho PhotoImage.put): ô bo góc như ô tích của ui_style (viền `edge`, nền `fill`; đang tích:
    cả ô màu `fill`, dấu ✓ màu `mark`), mép mịn nhờ lấy mẫu 3 x 3 điểm mỗi điểm ảnh, pha sẵn với màu nền `bg`."""
    key = (size, on, fill, edge, mark, bg, bw)
    if key in _boxes:
        return _boxes[key]
    r = size * 0.22
    tick = [(0.25 * size, 0.52 * size), (0.43 * size, 0.70 * size), (0.76 * size, 0.33 * size)]
    half = size * 0.13 / 2

    def inside(x, y, inset):
        lo, hi, rr = inset, size - inset, max(0.0, r - inset)
        if not (lo <= x <= hi and lo <= y <= hi):
            return False
        dx, dy = max(lo + rr - x, 0, x - (hi - rr)), max(lo + rr - y, 0, y - (hi - rr))
        return dx * dx + dy * dy <= rr * rr

    def near(x, y):
        for (ax, ay), (bx, by) in zip(tick, tick[1:]):
            vx, vy = bx - ax, by - ay
            t = max(0.0, min(1.0, ((x - ax) * vx + (y - ay) * vy) / (vx * vx + vy * vy)))
            if (ax + t * vx - x) ** 2 + (ay + t * vy - y) ** 2 <= half * half:
                return True
        return False

    layers = ([(fill, lambda x, y: inside(x, y, 0))] if on else [(edge, lambda x, y: inside(x, y, 0)),
                                                                  (fill, lambda x, y: inside(x, y, bw))])
    if on:
        layers.append((mark, near))
    rows, steps = [], [(i + 0.5) / 3 for i in range(3)]
    for py in range(size):
        row = []
        for px in range(size):
            color = rgb(bg)
            for layer, test in layers:
                a = sum(test(px + sx, py + sy) for sx in steps for sy in steps) / 9
                if a:
                    color = tuple(c + (l - c) * a for c, l in zip(color, rgb(layer)))
            row.append('#' + ''.join(f'{round(c):02x}' for c in color))
        rows.append('{' + ' '.join(row) + '}')
    _boxes[key] = ' '.join(rows)
    return _boxes[key]


class _Check:
    """Ô tích tự vẽ: ô tích của Windows trong tk có viền nổi đen / xám không đổi màu được. Ô thẳng hàng với dòng chữ đầu
    (chữ dài xuống dòng), bấm vào ô hay chữ đều được, Tab tới rồi Space để tích, viền màu nhấn khi đang chọn bằng phím."""

    def __init__(self, owner, parent, label, var):
        self.owner, self.var, self.enabled, self.hot = owner, var, True, False
        c, px = owner.c, owner.px
        self.frame = tk.Frame(parent, bg=c['bg'], takefocus=1, cursor='hand2', highlightthickness=px(1),
                              highlightbackground=c['bg'], highlightcolor=c['accent'])
        self.frame.check = self                     # widgets[...] là khung này; test bấm qua frame.check.toggle()
        self.size = px(16)
        # tâm ô ngang tâm chữ thường / chữ hoa của dòng đầu (0,3 em trên đường chân chữ), không phải tâm cả dòng: dòng chữ
        # Segoe UI chừa chỗ cho dấu tiếng Việt phía trên nên tâm dòng cao hơn chữ ~4 px, ô trông bị lệch lên (Đại ca 08/12)
        ascent = tkfont.Font(root=parent, family=FONT, size=10).metrics('ascent')
        em = parent.winfo_fpixels('1p') * 10
        self.box = tk.Label(self.frame, bg=c['bg'], bd=0)
        self.box.pack(side='left', anchor='n', pady=(max(0, round(1 + ascent - 0.3 * em - self.size / 2)), 0))   # 1: pady của nhãn
        self.label = tk.Label(self.frame, text=label, bg=c['bg'], fg=c['fg'], font=(FONT, 10), justify='left', anchor='w',
                              wraplength=owner.inner - self.size - px(12))
        self.label.pack(side='left', fill='x', padx=(px(8), 0))
        self.images = {}
        for w in (self.frame, self.box, self.label):
            w.bind('<Button-1>', self.toggle)
            w.bind('<Enter>', lambda e: self.hover(True))
            w.bind('<Leave>', lambda e: self.hover(False))
        self.frame.bind('<space>', self.toggle)
        self.trace = var.trace_add('write', lambda *a: self.draw())
        self.frame.bind('<Destroy>', lambda e: self.untrace() if e.widget is self.frame else None)
        self.draw()

    def untrace(self):
        try:
            self.var.trace_remove('write', self.trace)
        except tk.TclError:
            pass

    def toggle(self, event=None):
        if self.enabled:
            self.var.set(not self.var.get())
        return 'break'

    def hover(self, hot):
        self.hot = hot
        self.draw()

    def set_enabled(self, enabled):
        self.enabled = enabled
        self.label.configure(fg=self.owner.c['fg'] if enabled else self.owner.c['muted'])
        for w in (self.frame, self.box, self.label):
            w.configure(cursor='hand2' if enabled else 'arrow')
        self.draw()

    def draw(self):
        c, on = self.owner.c, bool(self.var.get())
        hot = self.hot and self.enabled
        off_color = mix(c['muted'], c['bg'], 0.45)
        if on:
            fill = c['accent'] if self.enabled else off_color
            fill = mix(c['accent'], c['fg'], 0.2) if hot else fill
            data = _box_data(self.size, True, fill, fill, self.owner.on_accent, c['bg'], 1.3)
        elif self.enabled:
            data = _box_data(self.size, False, c['hover'] if hot else c['panel'], c['fg'] if hot else c['muted'],
                             None, c['bg'], 1.3)
        else:
            data = _box_data(self.size, False, c['panel'], off_color, None, c['bg'], 1.3)
        if data not in self.images:
            image = tk.PhotoImage(master=self.frame, width=self.size, height=self.size)
            image.put(data)
            self.images[data] = image
        self.box.configure(image=self.images[data])


class _Scroll:
    """Thanh cuộn mảnh tự vẽ cho ô chữ (thanh cuộn của Windows trong tk không đổi màu được). Kéo con trượt, bấm vào rãnh."""

    def __init__(self, canvas, view, color, hot_color):
        self.canvas, self.view, self.color, self.hot_color = canvas, view, color, hot_color
        self.first, self.last, self.hot, self.grab = 0.0, 1.0, False, None
        canvas.bind('<Configure>', lambda e: self.draw())
        canvas.bind('<Button-1>', self.press)
        canvas.bind('<B1-Motion>', self.drag)
        canvas.bind('<ButtonRelease-1>', lambda e: setattr(self, 'grab', None))
        canvas.bind('<Enter>', lambda e: self.set_hot(True))
        canvas.bind('<Leave>', lambda e: self.set_hot(False))

    def set(self, first, last):
        self.first, self.last = float(first), float(last)
        self.draw()

    def set_hot(self, hot):
        self.hot = hot
        self.draw()

    def draw(self):
        c = self.canvas
        c.delete('all')
        if self.last - self.first >= 0.999:
            return                                  # chữ vừa ô: không có con trượt
        w, h = c.winfo_width(), c.winfo_height()
        thick = max(2, w // 2)
        y0 = thick / 2 + (h - thick) * self.first
        y1 = max(y0, thick / 2 + (h - thick) * self.last - thick)
        c.create_line(w / 2, y0 + thick / 2, w / 2, y1 + thick / 2, width=thick, capstyle='round',
                      fill=self.hot_color if self.hot or self.grab else self.color)

    def press(self, event):
        h = max(1, self.canvas.winfo_height())
        if not h * self.first <= event.y <= h * self.last:            # bấm vào rãnh: nhảy tới đó
            self.view('moveto', event.y / h - (self.last - self.first) / 2)
        self.grab = (event.y, self.first)

    def drag(self, event):
        if self.grab:
            y, first = self.grab
            self.view('moveto', first + (event.y - y) / max(1, self.canvas.winfo_height()))


class ReportWindow:
    """Cửa sổ Báo lỗi (kind 'bug') / Góp ý ('idea'). `colors`: Skin.colors của tool hoặc bảng màu của cửa sổ chung; chỉ dùng
    các khoá cả hai có: bg, panel, hover, fg, muted, border, accent, bad. Các widget có tên nằm trong `widgets` (cho test)."""
    WIDTH = 520             # px ở tỉ lệ 100 %
    ENTER_WAIT = 0.6        # giây đầu sau khi mở cửa sổ: bỏ qua Enter (Enter vừa bấm "Có" ở hộp hỏi, hay đang giữ Enter)
    DETAILS_LINES = 7       # số dòng của ô thông tin kỹ thuật
    SHORT_DETAILS = 4       # số dòng của ô đó khi cửa sổ cao hơn màn hình

    def __init__(self, parent, kind, ctx, colors, lang):
        self.kind, self.ctx, self.c, self.lang = kind, ctx, colors, lang
        self.scale = parent.winfo_fpixels('1i') / 96
        self.on_accent = colors['bg'] if _dark(colors) else '#ffffff'     # chữ trên nền màu nhấn
        self.pad = self.px(20)
        self.inner = self.px(self.WIDTH) - 2 * self.pad
        self.widgets, self.main, self.body = {}, None, None
        self.url = self.clip = self.file = None
        self.busy_job = self.file_job = None
        self.details = details_text(ctx, lang) if kind == 'bug' else ''
        owner = parent.winfo_toplevel()
        self.win = tk.Toplevel(owner, bg=colors['bg'])
        self.win.report = self
        self.win.withdraw()                         # dựng xong mới hiện: không nháy
        self.win.title(text('title_' + kind, lang))
        self.win.resizable(False, False)
        self.win.transient(owner)
        self.win.protocol('WM_DELETE_WINDOW', self.close)
        self.win.bind('<Escape>', lambda e: self.close())
        self.win.bind('<Return>', self.enter)
        self.win.bind('<KeyRelease-Return>', self.enter_up)
        self.enter_down, self.enter_up_time = False, None
        self.include = tk.BooleanVar(self.win, True)
        self.pictures = tk.BooleanVar(self.win, False)
        self.main_panel()
        title_bar(self.win, colors)
        self.win.update_idletasks()
        left, top, right, bottom = self.work_area(owner)
        bar = self.px(40)                           # thanh tiêu đề và viền (reqheight chỉ tính phần trong)
        w, h = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
        x = owner.winfo_rootx() + (owner.winfo_width() - w) // 2
        y = owner.winfo_rooty() + (owner.winfo_height() - h) // 3
        x, y = max(left, min(x, right - w)), max(top, min(y, bottom - h - bar))
        self.win.geometry(f'+{x}+{y}')
        self.win.deiconify()
        self.win.focus_set()
        self.opened = time.monotonic()

    def px(self, n):
        return max(1, int(round(n * self.scale)))

    @staticmethod
    def work_area(widget):
        """Vùng dùng được (trừ taskbar) của màn hình chứa cửa sổ `widget` (MonitorFromWindow + GetMonitorInfoW, rcWork):
        left, top, right, bottom. Không hỏi được thì cả vùng màn hình ảo (mọi màn hình)."""
        class Info(ctypes.Structure):
            _fields_ = [('size', wintypes.DWORD), ('full', wintypes.RECT), ('work', wintypes.RECT), ('flags', wintypes.DWORD)]
        try:
            user32 = ctypes.WinDLL('user32')        # bản riêng: đặt restype ở đây không đổi hàm của module khác
            user32.MonitorFromWindow.restype = ctypes.c_void_p
            monitor = user32.MonitorFromWindow(wintypes.HWND(widget.winfo_id()), 2)     # 2: màn hình gần nhất
            info = Info(ctypes.sizeof(Info))
            if monitor and user32.GetMonitorInfoW(ctypes.c_void_p(monitor), ctypes.byref(info)):
                return info.work.left, info.work.top, info.work.right, info.work.bottom
        except (OSError, AttributeError, ctypes.ArgumentError, tk.TclError):
            pass
        try:
            left, top, width, height = (ctypes.windll.user32.GetSystemMetrics(n) for n in (76, 77, 78, 79))
            return left, top, left + width, top + height
        except (OSError, AttributeError):
            return 0, 0, 10 ** 5, 10 ** 5

    # -------------------------------------------------- widget dùng chung
    def new_body(self):
        if self.body is not None:
            self.body.destroy()
        self.widgets, self.main = {}, None
        self.body = tk.Frame(self.win, bg=self.c['bg'], padx=self.pad, pady=self.px(16))
        self.body.pack(fill='both', expand=True)
        tk.Frame(self.body, bg=self.c['bg'], width=self.inner, height=1).pack()     # cố định bề rộng: chữ xuống dòng bên trong
        return self.body

    def label(self, parent, name, value, fg=None, font=(FONT, 10), pady=(0, 0), wrap=None):
        bg = parent.cget('bg')
        w = tk.Label(parent, text=value, bg=bg, fg=fg or self.c['fg'], font=font, justify='left', anchor='w',
                     wraplength=wrap or self.inner)
        w.pack(fill='x', anchor='w', pady=pady)
        self.widgets[name] = w
        return w

    def button(self, parent, name, label, command, main=False):
        """Nút phẳng: nút chính tô màu nhấn, nút khác nền panel viền 1 px; rê chuột đổi màu; viền focus khi chọn bằng Tab.
        Trả về nút; đặt nút bằng pack / grid khung bọc nó (button.master)."""
        c = self.c
        fill, fg = (c['accent'], self.on_accent) if main else (c['panel'], c['fg'])
        hover = mix(c['accent'], c['fg'], 0.2) if main else c['hover']
        edge = tk.Frame(parent, bg=c['accent'] if main else c['border'], padx=1, pady=1)
        b = tk.Button(edge, text=label, command=command, font=(FONT, 10), bg=fill, fg=fg, activebackground=hover,
                      activeforeground=fg, disabledforeground=mix(fg, fill, 0.55), relief='flat', overrelief='flat', bd=0,
                      highlightthickness=self.px(2), highlightbackground=fill, highlightcolor=fg if main else c['accent'],
                      padx=self.px(12), pady=self.px(3), cursor='hand2')
        b.pack(fill='both', expand=True)

        def paint(hot):
            color = hover if hot and str(b.cget('state')) != 'disabled' else fill
            b.configure(bg=color, highlightbackground=color)
        b.bind('<Enter>', lambda e: paint(True))
        b.bind('<Leave>', lambda e: paint(False))
        self.widgets[name] = b
        if main:
            self.main = b
        return b

    def enter(self, event=None):
        """Enter: bấm nút đang được chọn bằng Tab, không thì nút chính. Bỏ qua Enter trong ENTER_WAIT giây đầu (Enter của hộp
        "Báo lỗi này?" không được bấm luôn nút gửi khi người chơi chưa đọc gì) và Enter tự lặp khi giữ phím."""
        if event is not None:
            # giữ phím: Tk gửi KeyPress lặp lại (không có KeyRelease ở giữa), hoặc cặp KeyRelease + KeyPress cùng thời điểm
            repeat = self.enter_down or (self.enter_up_time is not None and getattr(event, 'time', None) == self.enter_up_time)
            self.enter_down = True
            if repeat:
                return
        if time.monotonic() - self.opened < self.ENTER_WAIT:
            return
        try:
            focus = self.win.focus_get()
        except (KeyError, tk.TclError):
            focus = None
        target = focus if isinstance(focus, tk.Button) else self.main
        if target is not None and target.winfo_exists() and str(target.cget('state')) != 'disabled':
            target.invoke()

    def enter_up(self, event=None):
        """Nhả Enter: lần bấm sau là một lần bấm mới."""
        self.enter_down = False
        self.enter_up_time = getattr(event, 'time', None)

    def close(self):
        for job in (self.busy_job, self.file_job):
            if job:
                try:
                    self.win.after_cancel(job)
                except tk.TclError:
                    pass
        if _windows.get(self.ctx.get('key')) is self.win:
            del _windows[self.ctx.get('key')]
        try:
            self.win.destroy()
        except tk.TclError:
            pass

    # -------------------------------------------------- bước 1: xem trước, chọn nơi gửi
    def main_panel(self):
        c, px = self.c, self.px
        body = self.new_body()
        if self.kind == 'idea':                     # báo lỗi: không có câu giới thiệu, chỉ những gì cần chọn (Đại ca 08/12)
            self.label(body, 'intro', text('intro_idea', self.lang), pady=(px(4), 0))
        if self.kind == 'bug':
            have, latest = self.ctx.get('version', ''), _call(self.ctx, 'latest')
            if version_tuple(latest) and version_tuple(latest) > version_tuple(have):
                box = tk.Frame(body, bg=c['panel'], highlightthickness=1, highlightbackground=c['border'], padx=px(12),
                               pady=px(8))
                box.pack(fill='x', pady=(px(12), 0))
                self.label(box, 'old_version', text('old_version', self.lang, have=have, latest=latest.lstrip('vV')),
                           wrap=self.inner - px(26))
                self.button(box, 'download', text('download', self.lang),
                            lambda: open_link(RELEASES_URL)).master.pack(anchor='w', pady=(px(8), 0))
            self.details_part(body)
            if callable(self.ctx.get('make_file')):
                self.file_part(body)
        row = tk.Frame(body, bg=c['bg'])
        row.pack(fill='x', pady=(px(18), 0))
        row.columnconfigure((0, 1), weight=1, uniform='go')
        gap = px(12)
        # Gửi riêng là nút chính, bên trái (Enter bấm nút này): phần lớn người chơi không có tài khoản GitHub (Đại ca 08/12)
        for col, route in enumerate(('private', 'github')):
            b = self.button(row, 'go_' + route, text('go_' + route, self.lang), lambda r=route: self.go(r),
                            main=route == 'private')
            b.master.grid(row=0, column=col, sticky='ew', padx=(0, gap // 2) if col == 0 else (gap // 2, 0))
            note = tk.Label(row, text=text(f'go_{route}_note', self.lang), bg=c['bg'], fg=c['muted'], font=(FONT, 9),
                            justify='left', anchor='nw', wraplength=(self.inner - gap) // 2)
            note.grid(row=1, column=col, sticky='new', padx=(0, gap // 2) if col == 0 else (gap // 2, 0), pady=(px(4), 0))
            self.widgets[f'go_{route}_note'] = note

    def details_part(self, body):
        """Một dòng: ô tích Gửi kèm thông tin kỹ thuật, ghi chú đã che tên, nút chữ Xem ▸ mở / đóng ô chữ (đóng sẵn: cửa sổ
        gọn; người chơi vẫn xem được hết trước khi gửi)."""
        c, px = self.c, self.px
        row = tk.Frame(body, bg=c['bg'])
        row.pack(fill='x', pady=(px(12), 0))
        toggle = tk.Label(row, text=text('details_show', self.lang), bg=c['bg'], fg=c['accent'], font=(FONT, 10),
                          cursor='hand2', takefocus=1, highlightthickness=px(1), highlightbackground=c['bg'],
                          highlightcolor=c['accent'])
        toggle.pack(side='right', anchor='n')
        self.widgets['details_toggle'] = toggle
        box = tk.Frame(body, bg=c['panel'], highlightthickness=1, highlightbackground=c['border'])
        view = tk.Text(box, height=self.DETAILS_LINES, width=1, wrap='word', font=(FONT, 9), bg=c['panel'], fg=c['fg'], relief='flat', bd=0,
                       highlightthickness=0, padx=px(8), pady=px(6), insertbackground=c['fg'], selectbackground=c['accent'],
                       selectforeground=self.on_accent, inactiveselectbackground=c['hover'], cursor='arrow',
                       takefocus=1)                 # Tab tới được (ô 'disabled' mặc định bị Tab bỏ qua), phím mũi tên cuộn
        view.insert('1.0', self.details)
        view.configure(state='disabled')            # chỉ đọc (vẫn chọn và chép được)
        for key, amount, what in (('<Up>', -1, 'units'), ('<Down>', 1, 'units'), ('<Prior>', -1, 'pages'),
                                  ('<Next>', 1, 'pages')):
            view.bind(key, lambda e, n=amount, u=what: view.yview_scroll(n, u) or 'break')
        view.bind('<Home>', lambda e: view.yview_moveto(0) or 'break')
        view.bind('<End>', lambda e: view.yview_moveto(1) or 'break')
        bar = tk.Canvas(box, width=px(10), height=1, bg=c['panel'], highlightthickness=0, bd=0)   # cao theo ô chữ (mặc định 7 cm)
        self.scroll = _Scroll(bar, view.yview, mix(c['panel'], c['muted'], 0.45), mix(c['panel'], c['muted'], 0.8))
        view.configure(yscrollcommand=self.scroll.set)
        bar.pack(side='right', fill='y', padx=(0, px(2)), pady=px(3))
        view.pack(side='left', fill='both', expand=True)
        view.bind('<FocusIn>', lambda e: box.configure(highlightbackground=c['accent']))
        view.bind('<FocusOut>', lambda e: box.configure(highlightbackground=c['border']))
        self.widgets['details_box'] = view
        check = _Check(self, row, text('details_include', self.lang), self.include)
        check.frame.pack(side='left', anchor='n')
        toggle.lift()                               # Tab: ô tích trước, rồi Xem ▸ (thứ tự trên màn hình)
        self.widgets['details_include'] = check.frame
        # bỏ tích: chữ trong ô mờ đi (chỉ dòng phiên bản / tool được gửi)
        self.include.trace_add('write', lambda *a: view.winfo_exists() and view.configure(
            fg=c['fg'] if self.include.get() else c['muted']))
        note = tk.Label(row, text=text('details_scrubbed', self.lang), bg=c['bg'], fg=c['muted'], font=(FONT, 9))
        note.pack(side='left', anchor='n', padx=(px(4), 0), pady=(px(3), 0))
        self.widgets['details_scrubbed'] = note

        def show(event=None):
            opened = not box.winfo_manager()
            if opened:
                box.pack(fill='x', after=row, pady=(px(6), 0))
            else:
                box.pack_forget()
            toggle.configure(text=text('details_hide' if opened else 'details_show', self.lang))
            self.keep_on_screen()
            return 'break'
        for key in ('<Button-1>', '<space>', '<Return>'):
            toggle.bind(key, show)

    def keep_on_screen(self):
        """Cửa sổ vừa cao lên (mở ô thông tin kỹ thuật): ô chữ thấp lại nếu cửa sổ cao hơn vùng màn hình, rồi đẩy cửa sổ lên
        cho đáy không lọt xuống dưới taskbar."""
        self.win.update_idletasks()
        left, top, right, bottom = self.work_area(self.win)
        bar = self.px(40)
        box = self.widgets.get('details_box')
        if box is not None and box.master.winfo_manager():
            box.configure(height=self.DETAILS_LINES)            # cao lại như thường (vd. cửa sổ đã sang màn hình lớn hơn)
            self.win.update_idletasks()
            if self.win.winfo_reqheight() + bar > bottom - top:
                box.configure(height=self.SHORT_DETAILS)        # vẫn cao hơn vùng màn hình: ô thấp lại (cuộn được)
                self.win.update_idletasks()
        h = self.win.winfo_reqheight()
        if self.win.winfo_y() + h + bar > bottom:
            self.win.geometry(f'+{self.win.winfo_x()}+{max(top, bottom - h - bar)}')

    def file_part(self, body):
        """Một dòng: File log (không bắt buộc) bên trái, nút Tạo file bên phải. Ô tích kèm ảnh game (ít dùng, có tên người chơi)
        chỉ hiện sau khi đã tạo file một lần (file_made)."""
        c, px = self.c, self.px
        self.picture_check = None
        kind = self.ctx.get('pictures')
        if kind in ('game', 'drafts'):
            self.picture_check = _Check(self, body, text('file_drafts' if kind == 'drafts' else 'file_pictures', self.lang),
                                        self.pictures)
            self.widgets['file_pictures'] = self.picture_check.frame
        self.busy_note = tk.Label(body, text=text('file_busy', self.lang), bg=c['bg'], fg=c['muted'], font=(FONT, 9),
                                  justify='left', anchor='w', wraplength=self.inner)
        self.widgets['file_busy'] = self.busy_note
        self.file_row = tk.Frame(body, bg=c['bg'])
        self.file_row.pack(fill='x', pady=(px(10), 0))
        title = tk.Label(self.file_row, text=text('file_title', self.lang), bg=c['bg'], fg=c['fg'], font=(FONT, 10))
        title.pack(side='left')
        self.widgets['file_title'] = title
        self.button(self.file_row, 'file_create', text('file_create', self.lang), self.make_file).master.pack(side='right')
        self.show_button = self.button(self.file_row, 'file_show', text('file_show', self.lang),
                                       lambda: self.file and reveal(self.file))
        self.show_button.master.lower(self.widgets['file_create'].master)    # Tab: Mở thư mục (bên trái) trước Tạo lại
        self.file_note = self.label(body, 'file_done', '', pady=(px(4), 0))
        self.file_note.pack_forget()
        self.watch_busy()

    def watch_busy(self):
        """Dòng "tool đang chạy" hiện / ẩn theo ctx['busy'](), xem lại mỗi giây."""
        self.busy_job = None
        if not self.busy_note.winfo_exists():
            return
        if self.ctx.get('busy_note') and _call(self.ctx, 'busy', False):     # chỉ tool có phần bị bỏ khi đang chạy
            self.busy_note.pack(fill='x', anchor='w', after=self.file_row, pady=(self.px(4), 0))   # ghi chú của dòng File log
        else:
            self.busy_note.pack_forget()
        self.busy_job = self.win.after(1000, self.watch_busy)

    def make_file(self):
        """Tạo file báo lỗi ở luồng riêng (selftest của Secret Shop mất vài giây); phần gọi tool cần Tk chạy ở đây trước."""
        details = _full(self.ctx, self.details)
        snapshot = dict(self.ctx, names=lambda n=tuple(_names(self.ctx)): n)
        pictures, result = bool(self.pictures.get()), {}

        def work():
            try:
                result['path'] = make_zip(snapshot, pictures, self.lang, details)
            except Exception as e:                  # đầy ổ đĩa, không có quyền ghi...
                result['error'] = e
        self.set_making(True)
        self.file_note.configure(text=text('file_making', self.lang), fg=self.c['muted'])
        self.file_note.pack(fill='x', anchor='w', after=self.file_row, pady=(self.px(4), 0))
        thread = threading.Thread(target=work, daemon=True)
        thread.start()
        self.file_job = self.win.after(100, self.file_made, thread, result)

    def file_made(self, thread, result):
        self.file_job = None
        if not self.file_note.winfo_exists():
            return
        if thread.is_alive():
            self.file_job = self.win.after(100, self.file_made, thread, result)
            return
        self.set_making(False)
        if 'path' in result:
            self.file = result['path']
            size = max(0.1, os.path.getsize(self.file) / 1_000_000)
            # số kiểu numfmt (dấu chấm thập phân, dấu phẩy hàng nghìn) ở cả hai ngôn ngữ
            self.file_note.configure(text=text('file_done', self.lang, size=f'{size:,.1f}'), fg=self.c['fg'])
            self.widgets['file_create'].configure(text=text('file_again', self.lang))      # bấm lần nữa: tạo lại
            self.show_button.master.pack(side='right', padx=(0, self.px(8)))
            if self.picture_check and not self.picture_check.frame.winfo_manager():
                self.picture_check.frame.pack(fill='x', after=self.file_note, pady=(self.px(6), 0))
                self.picture_check.frame.lift(self.file_note)                # Tab: ngay sau dòng file, trước hai nút gửi
                self.keep_on_screen()
        else:
            error = result.get('error')
            self.file_note.configure(text=text('file_failed', self.lang, error=f'{type(error).__name__}: {error}'),
                                     fg=self.c['bad'])

    def set_making(self, making):
        """Đang tạo file: khoá nút Tạo file, ô tích ảnh và hai nút gửi tới khi xong."""
        for name in ('file_create', 'go_github', 'go_private'):
            button = self.widgets.get(name)
            if button is not None:
                button.configure(state='disabled' if making else 'normal', cursor='arrow' if making else 'hand2')
                button.event_generate('<Leave>')
        if self.picture_check:
            self.picture_check.set_enabled(not making)

    # -------------------------------------------------- bước 2: trình duyệt đã mở
    def go(self, route):
        """Chép thông tin vào clipboard (chỉ khi báo lỗi: góp ý không đụng tới clipboard của người chơi, tool / phiên bản đã
        nằm trong đường dẫn), mở form (GitHub hoặc trang gửi riêng), chuyển sang phần "bước tiếp theo"."""
        include = self.kind == 'bug' and self.include.get()
        if self.kind == 'bug':
            self.clip = _full(self.ctx, self.details) if include else intro_line(self.ctx, self.lang)
        details = self.details if include else None
        self.url = (github_link(self.kind, self.ctx, details) if route == 'github'
                    else private_link(self.kind, self.ctx, details, self.lang))
        if self.clip is not None:
            copy_text(self.win, self.clip)
        self.next_panel(open_link(self.url))

    def next_panel(self, opened):
        c, px = self.c, self.px
        if self.busy_job:
            self.win.after_cancel(self.busy_job)
            self.busy_job = None
        body = self.new_body()
        if not opened:                              # trình duyệt không mở: việc cần làm trước hết là chép đường dẫn
            self.label(body, 'no_browser', text('no_browser', self.lang), fg=c['bad'], pady=(px(4), px(4)))
            row = tk.Frame(body, bg=c['bg'])
            row.pack(fill='x', pady=(0, px(14)))
            link = tk.Entry(row, font=(FONT, 9), fg=c['fg'], readonlybackground=c['panel'], bg=c['panel'], relief='flat',
                            bd=0, highlightthickness=1, highlightbackground=c['border'], highlightcolor=c['accent'],
                            selectbackground=c['accent'], selectforeground=self.on_accent, insertbackground=c['fg'])
            link.insert(0, self.url)
            link.configure(state='readonly')
            self.button(row, 'copy_link', text('copy_link', self.lang),
                        lambda: copy_text(self.win, self.url)).master.pack(side='right', padx=(px(8), 0))
            link.pack(side='left', fill='both', expand=True, ipady=px(4))
            self.widgets['link'] = link
        words = text('next_' + ('idea' if self.kind == 'idea' else 'bug'), self.lang)
        if not opened:                              # bỏ câu đầu "Trình duyệt đã mở." vì trình duyệt không mở
            parts = words.split('. ')[1:]
            if self.clip is not None:               # nút Chép đường dẫn thay mất thông tin trong clipboard: nút Chép thông tin
                parts[-1] = text('next_paste_details', self.lang)
            words = '. '.join(parts)
        self.label(body, 'next', words, pady=(0 if not opened else px(4), 0))
        has_file = bool(self.file) and os.path.isfile(self.file)     # file báo lỗi vừa tạo: nhắc kéo thả vào form
        if has_file:
            self.label(body, 'next_file', text('next_file', self.lang), pady=(px(6), 0))
        if opened:
            self.label(body, 'next_hidden', text('next_hidden', self.lang), fg=c['muted'], font=(FONT, 9), pady=(px(6), 0))
        self.label(body, 'thanks', text('thanks', self.lang), pady=(px(12), 0))
        row = tk.Frame(body, bg=c['bg'])
        row.pack(fill='x', pady=(px(18), 0))
        buttons = [('close', self.close, True), ('open_again', self.open_again, False)]
        if has_file:
            buttons.append(('file_show', lambda: reveal(self.file), False))
        if not opened and self.clip is not None:
            buttons.append(('copy_details', lambda: copy_text(self.win, self.clip), False))
        for name, command, main in buttons:
            self.button(row, name, text(name, self.lang), command, main=main).master.pack(side='right',
                                                                                           padx=(px(8), 0))
        # Tab đi từ trái sang phải: nút đặt từ phải sang (side='right') nên đổi thứ tự chọn
        for name, _, _ in reversed(buttons):
            self.widgets[name].master.lift()
        self.win.update_idletasks()

    def open_again(self):
        """Mở lại trang; báo lỗi: chép lại thông tin vào clipboard (thay cho nút Chép lại riêng, Đại ca 08/12)."""
        if self.clip is not None:
            copy_text(self.win, self.clip)
        opened = open_link(self.url)
        if opened == ('no_browser' in self.widgets):            # đổi giữa có / không có dòng "không mở được trình duyệt"
            self.next_panel(opened)


def window(key):
    """Cửa sổ báo lỗi đang mở của tool `key`, None nếu không có."""
    win = _windows.get(key)
    try:
        return win if win is not None and win.winfo_exists() else None
    except tk.TclError:
        return None


def open_report(parent, kind, ctx, colors, lang, error=None):
    """Mở cửa sổ Báo lỗi (kind 'bug') / Góp ý ('idea') trên cửa sổ tool `parent`; trả về cửa sổ (tk.Toplevel, .report là
    ReportWindow). Mỗi tool một cửa sổ: cửa sổ cùng loại đang mở thì đưa nó lên trước, khác loại thì thay bằng cửa sổ mới.
    Cửa sổ cùng loại còn ở bước 1 (chưa tạo file) hoặc có `error` thì cũng dựng lại: thông tin kỹ thuật và đường dẫn phải
    mới (trạng thái tool, lỗi vừa xảy ra), không giữ "Last error: none" của lúc mở trước.
    `error`: chữ của lỗi vừa xảy ra (ask_after_error), dùng khi ctx['last_error']() chưa có gì."""
    old = window(ctx.get('key'))
    if old is not None:
        rw = old.report
        stale = 'go_github' in rw.widgets and not rw.file_job and not rw.file     # bước 1, không có file đang / đã tạo
        if rw.kind == kind and not error and not stale:
            old.deiconify()
            old.lift()
            old.focus_force()
            return old
        old.report.close()
    if error:
        first = ctx.get('last_error')
        ctx = dict(ctx, last_error=lambda: (_call({'f': first}, 'f', '') or '') or error)
    win = ReportWindow(parent, 'idea' if kind == 'idea' else 'bug', ctx, colors, lang).win
    _windows[ctx.get('key')] = win
    return win


def _hub_blocked(parent):
    """Tool nằm trong cửa sổ chung và một tool khác đang tự bấm vào game (HubRoot.blocked = tên tool đó)?"""
    try:
        return bool(getattr(parent.winfo_toplevel(), 'blocked', None))
    except (tk.TclError, AttributeError):
        return False


def ask_after_error(parent, ctx, colors, lang, error_text):
    """Sau một lỗi bất ngờ: lần đầu trong lần chạy này (mỗi tool một lần) hỏi người chơi có muốn báo lỗi không (Có: mở cửa
    sổ Báo lỗi). Trả về True nếu đã hỏi; False nếu không hỏi (đã hỏi rồi, hoặc tool này / tool khác trong cửa sổ chung
    đang tự bấm vào game: không bật cửa sổ nào đè lên game; lần hỏi vẫn còn cho lỗi sau), khi đó tool hiện hộp báo lỗi cũ
    của nó."""
    key = ctx.get('key')
    if key in _asked or _call(ctx, 'busy', False) or _hub_blocked(parent):
        return False
    _asked.add(key)
    short = _cut(' '.join(str(error_text or '').split()), 300)
    if messagebox.askyesno(ctx.get('tool', 'Arkysuite'), text('ask_error', lang, error=short), icon='error', parent=parent):
        open_report(parent, 'bug', ctx, colors, lang, error=error_text)
    return True
