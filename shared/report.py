"""Report a problem / Send feedback window shared by the hub and every tool (specs/services/FEEDBACK.md).

Standard library and tkinter only: the hub has no cv2 / numpy, so ui_style cannot be used here.
Nothing is sent before the player presses Send, and only by the released exe (sys.frozen) or to ARKYSUITE_FEEDBACK_URL.
If the file cannot be made, nothing is sent. Once the text is accepted, a retry uploads the same bytes. The zip holds
exactly the pictures the player saw; files for GitHub never hold pictures.

ctx, built by each tool:
  tool (shown name), key (folder name, also sent), version, data (reports go to <data>/reports)
  details -> [(English label, value)], last_error -> str, log_tail -> str, make_file -> [(name in zip, path)] or None,
  busy -> bool, latest -> newest known version or None
  optional: run_details -> lines put first, theme -> 'dark' / 'light', busy_note (bool), names -> texts masked as <player>,
  game_pictures -> [Shot], stop picture first; load_shots -> [Shot], newest first, then only these are sent;
  shots_extra([ids]) -> [(name in zip, text or bytes)]; shots_done([sent ids], [dropped ids]), called once
game_pictures and load_shots run on a worker thread, shots_extra and shots_done on the Tk thread.
"""
import ctypes
import gc
import http.client
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
import traceback
from ctypes import wintypes
from tkinter import font as tkfont

import numfmt
import support
from theme import CORNERS

REPO_URL = support.REPO_URL
ISSUE_URL = REPO_URL + '/issues/new'
RELEASES_URL = REPO_URL + '/releases/latest'
FEEDBACK_URL = 'https://arkysuite-feedback.maiduchung2004.workers.dev'
FEEDBACK_ENV = 'ARKYSUITE_FEEDBACK_URL'
STATUS_URL = FEEDBACK_URL + '/status'
LEADERBOARD_URL = FEEDBACK_URL + '/leaderboard'
MAX_LINK = 2000
MAX_ZIP = 9_000_000
MAX_SUMMARY, MAX_TEXT, MAX_CONTACT, MAX_NICKNAME, MAX_FIELD = 120, 4000, 200, 40, 4000
BODY_MAX = 32768
MAX_SHOTS = 6
HTTP_TIMEOUT = 30
UPLOAD_BLOCK = 64 * 1024
REFERENCE = re.compile(r'[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}')
UPLOAD_TOKEN = re.compile(r'[0-9a-f]{64}')
KEEP_REPORTS = 5
MAX_DETAILS = 3000
ERROR_ROOM = 600
LOG_LINES, LOG_WIDTH, LINE_WIDTH = 30, 300, 600
TEXT_LIMIT, TEXT_START = 2_000_000, 64_000
CUT_NOTE = '… (full details on the clipboard: Ctrl+V)'
APP_DIR = (os.path.dirname(sys.executable) if getattr(sys, 'frozen', False)
           else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_FOLDERS = ('Arkysuite', 'E7SecretShop')
COMMON_USERS = ('admin', 'administrator', 'user', 'public')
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
    'summary': {'en': 'Summary', 'vi': 'Tóm tắt'},
    'what': {'en': 'What happened? (optional)', 'vi': 'Chuyện gì đã xảy ra? (không bắt buộc)'},
    'what_hint': {'en': 'What you were doing, and what the tool did differently than expected',
                  'vi': 'Bạn đang làm gì, tool làm gì khác với mong đợi'},
    'idea_box': {'en': 'Your feedback', 'vi': 'Góp ý của bạn'},
    'attach': {'en': 'Attach the report file', 'vi': 'Gửi kèm file báo lỗi'},
    'run_label': {'en': 'Run', 'vi': 'Lần chạy'},
    'attach_note': {'en': 'logs, settings, device info; user and computer names hidden',
                    'vi': 'log, cài đặt, thông tin máy; đã che tên người dùng, tên máy'},
    'details_show': {'en': 'Show ▸', 'vi': 'Xem ▸'},
    'details_hide': {'en': 'Hide ▾', 'vi': 'Ẩn ▾'},
    'file_pictures': {'en': 'Add game screenshots', 'vi': 'Kèm ảnh chụp game'},
    'stop_picture': {'en': 'The screen when the tool stopped. Pictures sent: {n}.',
                     'vi': 'Màn hình lúc tool dừng. Số ảnh sẽ gửi: {n}.'},
    'game_picture': {'en': 'Game screenshot', 'vi': 'Ảnh chụp game'},
    'file_drafts': {'en': "Add recorded draft pictures (both players' names hidden)",
                    'vi': 'Kèm ảnh lượt draft đã lưu (đã che tên hai người chơi)'},
    'file_busy': {'en': 'A run is going: the file is made without the self-test.',
                  'vi': 'Tool đang chạy: file được tạo mà không có phần tự kiểm tra.'},
    'file_making': {'en': 'Creating the file…', 'vi': 'Đang tạo file…'},
    'file_failed': {'en': 'The file could not be created: {error}', 'vi': 'Không tạo được file: {error}'},
    'file_not_made': {'en': 'Nothing was sent: the report file could not be created ({error}). Send again, or untick the report '
                            'file to send only the text.',
                      'vi': 'Chưa gửi gì: không tạo được file báo lỗi ({error}). Hãy gửi lại, hoặc bỏ tích file báo lỗi để chỉ '
                            'gửi phần chữ.'},
    'file_fixed': {'en': 'The text has been received. Send again sends this same file.',
                   'vi': 'Phần chữ đã được nhận. Gửi lại sẽ gửi đúng file này.'},
    'contact': {'en': 'Email for a reply (optional)', 'vi': 'Email để tác giả trả lời (không bắt buộc)'},
    'nickname': {'en': 'Leaderboard nickname (optional)', 'vi': 'Biệt danh trên BXH (không bắt buộc)'},
    'private_note': {'en': 'Only the developer reads it; it is not public. The version and device info are sent with it, no '
                           'need to write them.',
                     'vi': 'Chỉ tác giả đọc được, không công khai. Phiên bản và thông tin máy được gửi kèm, không cần ghi.'},
    'private_note_idea': {'en': 'Only the developer reads it; it is not public.',
                          'vi': 'Chỉ tác giả đọc được, không công khai.'},
    'send': {'en': 'Send', 'vi': 'Gửi'},
    'send_again': {'en': 'Send again', 'vi': 'Gửi lại'},
    'cancel': {'en': 'Cancel', 'vi': 'Huỷ'},
    'sending': {'en': 'Sending…', 'vi': 'Đang gửi…'},
    'uploading': {'en': 'Uploading the file… {pct}%', 'vi': 'Đang tải file lên… {pct}%'},
    'need_summary': {'en': 'Please write a short summary.', 'vi': 'Hãy viết tóm tắt lỗi.'},
    'need_idea': {'en': 'Please write your feedback.', 'vi': 'Hãy viết góp ý của bạn.'},
    'sent': {'en': 'Sent. Reference: {id}', 'vi': 'Đã gửi. Mã: {id}'},
    'sent_note': {'en': 'Thank you! Every report and idea is read. Keep this reference to check its status and any reply. '
                        'If you left an email, the developer may reply by email.',
                  'vi': 'Cảm ơn bạn! Tác giả đọc mọi báo lỗi và góp ý. Giữ mã này để xem trạng thái và câu trả lời. '
                        'Nếu bạn để email, tác giả có thể trả lời qua email.'},
    'copy_id': {'en': 'Copy reference', 'vi': 'Chép mã'},
    'copied': {'en': 'Copied', 'vi': 'Đã chép'},
    'check_status': {'en': 'Check status', 'vi': 'Xem trạng thái'},
    'close': {'en': 'Close', 'vi': 'Đóng'},
    'github_bug': {'en': 'Report publicly on GitHub', 'vi': 'Báo công khai trên GitHub'},
    'github_idea': {'en': 'Post publicly on GitHub', 'vi': 'Góp ý công khai trên GitHub'},
    'no_connection': {'en': 'Could not send: no internet connection. Check your connection, then press Send again.',
                      'vi': 'Không gửi được: không có kết nối mạng. Kiểm tra mạng rồi bấm Gửi lại.'},
    'too_many_reports': {'en': 'Too many reports from this network. Wait a few minutes, then send again.',
                         'vi': 'Đang có quá nhiều báo lỗi từ mạng này. Đợi vài phút rồi gửi lại.'},
    'reports_paused': {'en': 'Reports are paused for now. Try again later, or report on GitHub.',
                       'vi': 'Chỗ nhận báo lỗi đang tạm nghỉ. Thử lại sau, hoặc báo trên GitHub.'},
    'file_too_big': {'en': 'The report file is too big ({size} MB, up to 9 MB). Untick the screenshots, then send again.',
                     'vi': 'File báo lỗi quá lớn ({size} MB, tối đa 9 MB). Bỏ tích ảnh rồi gửi lại.'},
    'not_sent_code': {'en': 'Could not send (code {code}). Send again, or report on GitHub.',
                      'vi': 'Không gửi được (mã {code}). Gửi lại, hoặc báo trên GitHub.'},
    'test_builds_not_sent': {'en': 'Test builds do not send reports. Please report on GitHub.',
                             'vi': 'Bản thử nghiệm không gửi báo lỗi. Hãy báo trên GitHub.'},
    'shots_title': {'en': 'Pictures to send ({n}), player names hidden', 'vi': 'Ảnh sẽ gửi ({n}), đã che tên người chơi'},
    'shots_note': {'en': 'Only the developer sees them; they are not public. Even with names hidden, the match can still be found '
                         'by its heroes. The copy on the server is deleted after 90 days; useful pictures may be kept as private '
                         'samples. Once sent, it cannot be taken back.',
                   'vi': 'Chỉ tác giả xem, không công khai. Dù đã che tên, vẫn có thể tìm ra trận đấu nhờ các tướng. Bản trên máy '
                         'chủ được xoá sau 90 ngày; ảnh hữu ích có thể được giữ lại làm mẫu riêng. Đã gửi thì không rút lại được.'},
    'shots_look': {'en': 'Look at every picture before sending.', 'vi': 'Hãy xem hết các ảnh trước khi gửi.'},
    'shots_too_big': {'en': 'The pictures are too big ({size} MB, up to 9 MB). Remove some, then send again.',
                      'vi': 'Ảnh quá lớn ({size} MB, tối đa 9 MB). Bỏ bớt ảnh rồi gửi lại.'},
    'shots_paused': {'en': 'Reports are paused for now. Try again later.', 'vi': 'Chỗ nhận báo lỗi đang tạm nghỉ. Hãy thử lại sau.'},
    'shots_not_sent': {'en': 'Could not send (code {code}). Send again.', 'vi': 'Không gửi được (mã {code}). Hãy gửi lại.'},
    'shots_test_build': {'en': 'Test builds do not send pictures.', 'vi': 'Bản thử nghiệm không gửi ảnh.'},
    'shots_summary': {'en': 'Pictures the tool was unsure about', 'vi': 'Ảnh tool đọc chưa chắc'},
    'shots_none': {'en': 'There are no pictures left to send.', 'vi': 'Không còn ảnh nào để gửi.'},
    'shots_empty': {'en': 'No saved picture can be sent.', 'vi': 'Không có ảnh đã lưu nào gửi được.'},
    'shots_preparing': {'en': 'Preparing the pictures…', 'vi': 'Đang chuẩn bị ảnh…'},
    'shots_failed': {'en': 'The saved pictures could not be opened.', 'vi': 'Không mở được ảnh đã lưu.'},
    'shot_remove': {'en': 'Remove', 'vi': 'Bỏ'},
    'shot_add': {'en': 'Add back', 'vi': 'Thêm lại'},
    'tip_shot_open': {'en': 'Click to enlarge', 'vi': 'Bấm để xem lớn'},
    'github_no_shots': {'en': 'The file for GitHub has no pictures.', 'vi': 'File cho GitHub không có ảnh.'},
    'no_browser_link_copied': {'en': 'Your browser did not open. The link is copied: paste it into your browser.',
                               'vi': 'Không mở được trình duyệt. Đường dẫn đã được chép: hãy dán vào trình duyệt.'},
    'ask_error': {'en': 'Something went wrong: {error}\n\nReport this problem? You see everything before it leaves your PC.',
                  'vi': 'Đã có lỗi: {error}\n\nBáo lỗi này? Bạn sẽ xem hết nội dung trước khi nó rời khỏi máy.'},
    'dont_ask_today': {'en': "Don't ask again today", 'vi': 'Không hỏi lại trong hôm nay'},
    'btn_report': {'en': 'Report', 'vi': 'Báo lỗi'},
}

_windows = {}
_prompts = {}
_boxes = {}
MUTE_FILE = 'report_mute.json'


def text(key, lang, **kw):
    out = TEXTS[key].get(lang, TEXTS[key]['en'])
    return out.format(**kw) if kw else out


def short_path(path):
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = ctypes.windll.kernel32.GetShortPathNameW(path, buf, len(buf))
        return buf.value if 0 < n < len(buf) else ''
    except (OSError, AttributeError, ctypes.ArgumentError, ValueError):
        return ''


def _json(s):
    return json.dumps(s)[1:-1]


def _plain(s):
    import unicodedata
    s = s.replace('đ', 'd').replace('Đ', 'D')
    return ''.join(ch for ch in unicodedata.normalize('NFKD', s) if not unicodedata.combining(ch))


def _path_forms(path):
    import urllib.parse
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
        for sep in ('\\', '/'):
            forms.add(urllib.parse.quote(sep.join(parts), safe=''))
    return forms


def _alternation(forms):
    return '|'.join(re.escape(f) for f in sorted(forms, key=len, reverse=True))


def _path_rule(paths, marker):
    forms = set().union(*(_path_forms(p) for p in paths)) if paths else set()
    if not forms:
        return None
    return re.compile(f'(?:{_alternation(forms)})(?![\\w.\\-~$])', re.IGNORECASE), marker


def _word_forms(values, plain=False):
    import urllib.parse
    forms = set()
    for v in values:
        forms |= {v, _json(v), urllib.parse.quote(v)}
        if plain:
            forms.add(_plain(v))
    return forms


def _word_rule(values, marker, letters_only=False):
    """Standalone words only (next to %xx counts); existing markers (<user>, [Filtered], %USERPROFILE%) stay.
    letters_only: only require no adjacent letter (final check, also catches a name followed by digits)."""
    forms = {f for f in _word_forms(values, plain=letters_only) if f}
    if not forms:
        return None
    side = r'[^\W\d_]' if letters_only else r'[^\W_]'
    before = f'(?:(?<=%[0-9A-Fa-f]{{2}})|(?<!{side})(?<![<\\[%]))'
    after = f'(?:(?=%[0-9A-Fa-f]{{2}})|(?!{side})(?![>\\]%]))'
    return re.compile(f'{before}(?:{_alternation(forms)}){after}', re.IGNORECASE), marker


def _identity(names):
    """(user names, computer names, player names) to mask. Minimum length 3, 3, 2; generic user names skipped."""
    users = {os.environ.get('USERNAME', ''), os.path.basename((os.environ.get('USERPROFILE') or '').rstrip('\\/'))}
    users = sorted(u.strip() for u in users if len(u.strip()) >= 3 and u.strip().lower() not in COMMON_USERS)
    pc = (os.environ.get('COMPUTERNAME') or '').strip()
    players = sorted({str(n).strip() for n in names or () if len(str(n).strip()) >= 2})
    return users, ([pc] if len(pc) >= 3 else []), players


EMULATOR_SERIAL = re.compile(r'(?i)(?:emulator-\d+|(?:127(?:\.\d{1,3}){3}|localhost|\[::1\]):\d+)')
SERIAL_RULES = (
    re.compile(r'(?i)(\b(?:adb_?serial|serial(?:_?no|_?number)?|device_?(?:id|serial))["\']?\s*[:=]\s*["\']?)'
               r'([^\s"\',;)\]}<>]+)'),
    re.compile(r'(?i)((?:^|(?<=\s))-s\s+["\']?)([^\s"\'<>]+)'),
    re.compile(r'(?im)^(\s*)([^\s<>]+)(?=\t(?:device|offline|unauthorized|recovery|sideload|bootloader|host|no permissions)\b)'),
    re.compile(r"(?i)(\bdevice ')([^'\s]+)(')"),
)
UNC_HOST = re.compile(r'''(?<![^\s"'(\[=,;])(\\\\(?:\\\\)?)(?![<.?\\])[^\\/\s"'<>|:*?]+''')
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
    (re.compile(rf'(?i)\b({SECRET_KEY})(\s*=\s*){SECRET_VALUE}'), r'\1\2[Filtered]'),
    (re.compile(rf'(?i)(["\'])({SECRET_KEY})\1(\s*:\s*){SECRET_VALUE}'), r'\1\2\1\3[Filtered]'),
    (re.compile(r'(?i)\b([a-z0-9_.-]*?(?:secret|passw(?:or)?d|pwd|token))(\s*:\s*)(?!\[Filtered\]|<)([^\s,;&}\]]+)'),
     r'\1\2[Filtered]'),
)
DRAFT_TIME = re.compile(r'(?i)(\bdrafts(?:[\\/]|%5C|%2F)+)\d{8}(?:_\d*){1,2}')
MENTION = re.compile(r'(?<![\w.])@(?=[A-Za-z0-9-])')
OTHER_USERS = re.compile(r'(?i)([\\/]{1,2})(Users)([\\/]{1,2})(?!(?:Public|Default|Default User|All Users)'
                         r'(?![^\\/\r\n"\'<>|:*?]))[^\\/\r\n"\'<>|:*?]+')


def _device(match):
    value = match.group(2)
    return (match.group(1) + (value if EMULATOR_SERIAL.fullmatch(value) else '<device>')
            + ''.join(g or '' for g in match.groups()[2:]))


def scrub(text, names=()):
    """Masks personal data; the order matters and a second pass changes nothing.
    a) program folder, data folder  b) user profile in every spelling (_path_forms)  c) other users' folders, network hosts,
    OneDrive organisation, Draft Helper match folders  d) PC name, then the Windows user name (whole word, 3+ letters, not
    admin / administrator / user / public)  e) `names`, then ADB serials of real devices  f) e-mail, IPv4 except 127.x,
    MAC, secrets  g) a zero-width space after @ so GitHub notifies nobody  h) lines still holding a user, PC or player name,
    also without accents, are removed.
    """
    if not text:
        return text
    local = os.environ.get('LOCALAPPDATA') or ''
    users, pcs, players = _identity(names)
    rules = [_path_rule([APP_DIR], '<Arkysuite>'),
             _path_rule([os.path.join(local, d) for d in DATA_FOLDERS] if local else [], '<data>'),
             _path_rule([os.environ.get('USERPROFILE') or ''], '%USERPROFILE%'),
             (OTHER_USERS, r'\1\2\3<user>'), (UNC_HOST, r'\1<host>'), (ONEDRIVE_ORG, r'\1<org>'),
             (DRAFT_TIME, r'\1<draft>'),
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
    """Only booleans, numbers and known choices are shown; other text may be a name or path, so it is <text>."""
    choices, settings = choices or {}, settings if isinstance(settings, dict) else {}
    lines = []
    for key in keys:
        if key not in settings:
            lines.append(f'{key}: (not set)')
            continue
        value = settings[key]
        if isinstance(value, bool) or (isinstance(value, (int, float)) and not math.isnan(value)):
            shown = json.dumps(value)
        elif isinstance(value, (str, int, float)) and key in choices and value in choices[key]:
            shown = str(value)
        else:
            shown = '<text>'
        lines.append(f'{key}: {shown}')
    return '\n'.join(lines)


def clean_nickname(value):
    s = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]+', '', str(value or ''))
    s = re.sub(r'\s+', ' ', s).strip()
    return s[:MAX_NICKNAME]


def clean_email(value):
    s = re.sub(r'[\x00-\x1f\x7f]+', '', str(value or ''))
    return s.strip()[:MAX_CONTACT]


def _settings_path():
    local = os.environ.get('LOCALAPPDATA') or ''
    return os.path.join(local, 'Arkysuite', 'settings.json') if local else ''


def _profile_path():
    local = os.environ.get('LOCALAPPDATA') or ''
    return os.path.join(local, 'Arkysuite', 'profile.json') if local else ''


def _load_profile():
    path = _profile_path()
    if not path:
        return None
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return {}


def _save_profile_field(key, value):
    path = _profile_path()
    if not path:
        return
    data = _load_profile()
    if data is None:
        data = {}
    if value:
        data[key] = value
    else:
        data.pop(key, None)
    try:
        write_json(path, data)
    except OSError:
        pass


def load_nickname():
    prof = _load_profile()
    if prof is not None:
        raw = prof.get('nickname', '')
        return clean_nickname(raw) if isinstance(raw, str) else ''
    path = _settings_path()
    if not path:
        return ''
    try:
        with open(path, encoding='utf-8') as f:
            raw = json.load(f).get('nickname', '')
    except (OSError, ValueError, AttributeError, TypeError):
        return ''
    return clean_nickname(raw) if isinstance(raw, str) else ''


def save_nickname(value):
    _save_profile_field('nickname', clean_nickname(value))


def load_email():
    prof = _load_profile()
    if prof is None:
        return ''
    raw = prof.get('email', '')
    return clean_email(raw) if isinstance(raw, str) else ''


def save_email(value):
    _save_profile_field('email', clean_email(value))


def latest_known():
    try:
        with open(os.path.join(os.environ['LOCALAPPDATA'], 'Arkysuite', 'settings.json'), encoding='utf-8') as f:
            latest = json.load(f).get('latest')
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        return None
    return latest if version_tuple(latest) else None


def version_tuple(value):
    """Not a version -> (). Shared with hub.py."""
    m = re.fullmatch(r'[vV]?(\d+(?:\.\d+)*)', value) if isinstance(value, str) else None
    return tuple(int(n) for n in m.group(1).split('.')) if m else ()


def _call(ctx, key, default=None):
    """Missing or failing ctx function -> default: the report window must not cause errors itself."""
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
    """Ask Tk only on the main thread; otherwise ask Windows."""
    root = getattr(tk, '_default_root', None)
    if root is not None and not getattr(root, 'ui_scale', None) and threading.current_thread() is threading.main_thread():
        try:
            return root.winfo_fpixels('1i') / 96
        except tk.TclError:
            pass
    try:
        return ctypes.windll.user32.GetDpiForSystem() / 96
    except (OSError, AttributeError):
        return None


def _system():
    import platform
    try:
        name = f'{platform.platform()} {platform.win32_edition() or ""}'.strip()
    except Exception:
        name = 'unknown'
    scale, chosen = _scale(), getattr(getattr(tk, '_default_root', None), 'ui_scale', None)
    return ' · '.join([f'Windows: {name}'] + ([f'scale {numfmt.percent(scale)}'] if scale else [])
                      + ([f'window size {numfmt.percent(chosen)}'] if chosen else [])
                      + [f'administrator: {"yes" if _elevated() else "no"}'])


def _cut(line, limit):
    return line if len(line) <= limit else line[:limit - 1].rstrip() + '…'


def intro_line(ctx):
    return f"Arkysuite {ctx.get('version', '?')} · {ctx.get('tool', 'Arkysuite')}"


def _app_line(ctx, lang):
    theme = _call(ctx, 'theme')
    where = 'installed' if getattr(sys, 'frozen', False) else 'from source'
    return f'App: {where}, language {lang}' + (f', theme {theme}' if theme else '')


def _lines(ctx, key):
    try:
        got = ctx[key]() if callable(ctx.get(key)) else []
        return [_cut(f'{label}: {value}', LINE_WIDTH) for label, value in got or []]
    except Exception as e:
        return [f'Details: not available ({type(e).__name__})']


def details_text(ctx, lang):
    names = _names(ctx)
    lines = [*_lines(ctx, 'run_details'), _system(), *_lines(ctx, 'details'), _app_line(ctx, lang)]
    error = scrub(_last_error(ctx), names)
    head = _cut(scrub('\n'.join(lines), names), MAX_DETAILS - (ERROR_ROOM if error else 0))
    return head + '\n' + _cut('Last error: ' + error, MAX_DETAILS - len(head) - 1) if error else head


def _log_tail(value):
    lines = str(value or '').splitlines()[-LOG_LINES:]
    return '\n'.join(_cut(line, LOG_WIDTH) for line in lines)


def _full(ctx, details):
    error = _last_error(ctx)
    parts = [intro_line(ctx), details, '', 'Last log lines:', _log_tail(_call(ctx, 'log_tail', '')) or 'none']
    if error:
        parts += ['', 'Full last error:', error]
    return scrub('\n'.join(parts), _names(ctx))


def full_text(ctx, lang):
    return _full(ctx, details_text(ctx, lang))


def log_tail(path, lines=LOG_LINES, size=64_000):
    """Logs written before 2.4 use the Windows ANSI code page ('mbcs'): fall back to it when UTF-8 fails, so
    accented user names stay correct and scrub can mask them."""
    try:
        with open(path, 'rb') as f:
            start = max(0, f.seek(0, 2) - size)
            f.seek(start)
            data = f.read()
    except OSError:
        return ''
    if start:
        data = data[data.find(b'\n') + 1:]
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        text = data.decode('mbcs', errors='replace')
    return '\n'.join(text.splitlines()[-lines:])


def short_error(error):
    """Type and message go first so they survive when the details are cut from the end. No variable values."""
    if not isinstance(error, BaseException):
        return ''
    head = ''.join(traceback.format_exception_only(type(error), error)).strip()
    frames = traceback.format_list(traceback.extract_tb(error.__traceback__)[-3:])
    return '\n'.join([head] + [frame.rstrip() for frame in frames])


def error_text(exc, val, tb):
    return (''.join(traceback.format_exception_only(exc, val))
            + ''.join(traceback.format_list(traceback.extract_tb(tb)[-3:]))).rstrip()


def write_json(path, obj, indent=1):
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path + '.part', 'w', encoding='utf-8') as f:
        json.dump(obj, f, indent=indent)
    os.replace(path + '.part', path)


def _q(value):
    import urllib.parse
    return urllib.parse.quote(str(value), safe='')


def _link(base, params, env=None):
    """`env` goes last because it is cut to keep the link within MAX_LINK; the full text is in the clipboard."""
    url = base + '&'.join(f'{k}={_q(v)}' for k, v in params)
    if not env:
        return url
    full = f'{url}&env={_q(env)}'
    if len(full) <= MAX_LINK:
        return full
    room = MAX_LINK - len(url) - len('&env=') - len(_q('\n' + CUT_NOTE))
    lo, hi = 0, len(env)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if len(_q(env[:mid])) <= room:
            lo = mid
        else:
            hi = mid - 1
    return f'{url}&env={_q(env[:lo].rstrip() + chr(10) + CUT_NOTE)}'


def github_link(kind, ctx, details=None, summary=''):
    """Never add labels / assignees: people without write access would get a 404 page."""
    tool, version = ctx.get('tool', 'Arkysuite'), ctx.get('version', '')
    if kind == 'idea':
        return _link(ISSUE_URL + '?', [('template', 'idea.yml'), ('title', '[Feedback] '), ('tool', tool),
                                       ('version', version)])
    title = f'[{tool}] ' + ' '.join(str(summary or '').split())[:MAX_SUMMARY]
    return _link(ISSUE_URL + '?', [('template', 'bug.yml'), ('title', title), ('tool', tool), ('version', version)],
                 details)


def explorer():
    """Full path: a bare name is searched in the program and current folders first, where a rogue explorer.exe
    could run as administrator."""
    return os.path.join(os.environ.get('SystemRoot') or 'C:\\Windows', 'explorer.exe')


def open_link(url):
    """An elevated tool opens the link through Explorer, so the browser keeps normal rights."""
    import webbrowser
    try:
        if _elevated():
            subprocess.Popen([explorer(), url])
            return True
        return bool(webbrowser.open(url))
    except Exception:
        return False


def copy_text(widget, value):
    """Tests replace this function to leave the real clipboard alone."""
    widget.clipboard_clear()
    widget.clipboard_append(value)


def open_status_page(widget, ref=''):
    url = STATUS_URL + (f'#{ref}' if ref else '')
    if open_link(url):
        return True
    copy_text(widget, url)
    return False


def open_leaderboard(widget):
    if open_link(LEADERBOARD_URL):
        return True
    copy_text(widget, LEADERBOARD_URL)
    return False


def reveal(path):
    try:
        subprocess.Popen(f'"{explorer()}" /select,"{os.path.normpath(path)}"')
    except OSError:
        pass


def _read_text(path):
    try:
        with open(path, 'rb') as f:
            size = f.seek(0, 2)
            f.seek(0)
            if size <= TEXT_LIMIT:
                return f.read().decode('utf-8', errors='replace')
            start = f.read(TEXT_START)
            f.seek(size - TEXT_LIMIT + TEXT_START)
            end = f.read()
    except OSError:
        return None
    start, end = (part.decode('utf-8', errors='replace') for part in (start, end))
    return f"{start.rpartition(chr(10))[0]}\n[lines cut here]\n{end.split(chr(10), 1)[-1]}"


class Shot:
    """`data`: the exact bytes stored in the zip as `arc`. decode(data, width, height) -> PNG of those same
    bytes, fitted in the box, never enlarged."""

    def __init__(self, id, label, arc, data, decode):
        self.id, self.label, self.arc, self.data, self.decode = id, label, arc, bytes(data), decode

    def view(self, max_w, max_h):
        return self.decode(self.data, max_w, max_h)


def make_zip(ctx, lang='en', details=None, shots=None, public=False):
    """`shots` bytes are stored unchanged (text is scrubbed); over MAX_ZIP raises SendError(413), never drops one.
    `public` (the GitHub file) never holds pictures. Safe on a worker thread (no Tk calls)."""
    if public and shots is not None:
        raise ValueError('pictures are never public')
    folder = os.path.join(ctx['data'], 'reports', *(['github'] if public else []))
    os.makedirs(folder, exist_ok=True)
    prefix = f"Arkysuite-{ctx['key']}-report-"
    path = os.path.join(folder, f'{prefix}{time.strftime("%Y%m%d-%H%M%S")}.zip')
    names = _names(ctx)
    files = list(ctx['make_file']() or []) if callable(ctx.get('make_file')) else []
    key = ctx.get('key')
    if public and key == 'draft-helper':
        # Its run logs hold the heroes and the time of each match: enough to look the match up.
        files = [f for f in files if not f[0].startswith('logs/run_')]
    if key and key != 'hub':
        hub_logs = os.path.join(os.path.dirname(os.path.abspath(ctx['data'])), 'logs')
        if os.path.isdir(hub_logs):
            for name in ('hub.log', f'{key}.log', f'{key}.prev.log'):
                src = os.path.join(hub_logs, name)
                if os.path.isfile(src) and os.path.getsize(src) > 0:
                    files.append((f'logs/hub/{name}', src))
    import zipfile
    part, done = path + '.part', {'details.txt'}
    with zipfile.ZipFile(part, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('details.txt', details if details is not None else full_text(ctx, lang))
        for arc, src in files:
            value = _read_text(src) if arc not in done else None
            if value is not None:
                z.writestr(arc, scrub(value, names))
                done.add(arc)
        for arc, value in shots or ():
            if arc in done:
                raise ValueError(f'two files named {arc}')
            if isinstance(value, str):
                z.writestr(arc, scrub(value, names))
            else:
                z.writestr(arc, value, compress_type=zipfile.ZIP_STORED)
            done.add(arc)
    size = os.path.getsize(part)
    if not public and size > MAX_ZIP:
        os.remove(part)
        raise SendError(413, 'file', size)
    os.replace(part, path)
    try:
        own = sorted(n for n in os.listdir(folder)
                     if n.startswith('Arkysuite-' if public else prefix) and n.endswith(('.zip', '.zip.part')))
    except OSError:
        own = []
    zips = [n for n in own if n.endswith('.zip')]
    old = [n for n in zips if n != os.path.basename(path)] if public else zips[:max(0, len(zips) - KEEP_REPORTS)]
    for name in [n for n in own if n.endswith('.part')] + old:
        try:
            os.remove(os.path.join(folder, name))
        except OSError:
            pass
    return path


class SendError(Exception):
    """code: HTTP status, 0 = no connection / timeout, or an error name for a bad response.
    stage: 'text' or 'file'. size: report file bytes when it is too large and nothing was sent."""

    def __init__(self, code, stage='text', size=None):
        super().__init__(f'{stage}: {code}')
        self.code, self.stage, self.size = code, stage, size


class FileError(Exception):
    """The report file could not be built or read (original error in __cause__); nothing was sent."""


class Cancelled(Exception):
    pass


def __getattr__(name):
    if name == '_NoRedirect':
        import urllib.request

        class _NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return None

        globals()['_NoRedirect'] = _NoRedirect
        return _NoRedirect
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')


class _Upload:
    def __init__(self, data, progress, cancelled):
        self.data, self.sent, self.progress, self.cancelled = data, 0, progress, cancelled

    def read(self, size=-1):
        if self.cancelled():
            raise Cancelled()
        size = UPLOAD_BLOCK if size is None or size < 0 else min(size, UPLOAD_BLOCK)
        block = self.data[self.sent:self.sent + size]
        self.sent += len(block)
        self.progress(self.sent * 100 // max(1, len(self.data)))
        return block


def feedback_url():
    """None = this build does not send. Under unittest only a local server (127.0.0.1 / localhost) is accepted:
    tests must never reach the real one."""
    url = (os.environ.get(FEEDBACK_ENV) or '').strip().rstrip('/')
    if not url and getattr(sys, 'frozen', False):
        url = FEEDBACK_URL
    if url and 'unittest' in sys.modules:
        import urllib.parse
        try:
            host = urllib.parse.urlsplit(url).hostname
        except ValueError:
            host = None
        if host not in ('127.0.0.1', 'localhost', '::1'):
            return None
    return url or None


def _request(url, data, method, headers):
    """No redirects. Returns (status, at most 4 KB of body); no connection or timeout raises SendError(0)."""
    import urllib.error
    import urllib.request
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.build_opener(__getattr__('_NoRedirect')).open(request, timeout=HTTP_TIMEOUT) as response:
            return response.status, response.read(4096)
    except urllib.error.HTTPError as e:
        e.close()
        return e.code, b''
    except (urllib.error.URLError, OSError) as e:
        raise SendError(0) from e
    except http.client.HTTPException as e:
        raise SendError(type(e).__name__) from e


def feedback_payload(kind, ctx, summary, text_, contact, details, has_file, nickname=''):
    """10 fields of the contract (9 legacy + optional nickname). Over BODY_MAX bytes, cut details first, then text."""
    bug = kind == 'bug'
    payload = {'kind': 'bug' if bug else 'idea', 'summary': summary.strip()[:MAX_SUMMARY] if bug else '',
               'text': text_.strip()[:MAX_TEXT], 'contact': contact.strip()[:MAX_CONTACT],
               'tool': str(ctx.get('key') or 'hub'), 'platform': 'pc', 'version': str(ctx.get('version', '')).lstrip('vV'),
               'details': (details or '')[:MAX_FIELD], 'has_file': bool(has_file) and bug,
               'nickname': clean_nickname(nickname)}
    for field in ('details', 'text'):
        over, value = len(_body(payload)) - BODY_MAX, payload[field]
        end = len(value)
        while over > 0 and end:
            end -= 1
            over -= len(_body(value[end])) - 2
        payload[field] = value[:end]
    return payload


def _body(payload):
    return json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def post_feedback(base, payload):
    """201 -> (report code, upload token or None); anything else raises SendError."""
    code, raw = _request(base + '/v1/feedback', _body(payload), 'POST',
                         {'Content-Type': 'application/json', 'User-Agent': f'Arkysuite/{payload["version"]}'})
    if code != 201:
        raise SendError(code)
    try:
        got = json.loads(raw.decode('utf-8'))
        ref, token = got['id'], got.get('upload') if payload['has_file'] else None
    except (ValueError, KeyError, TypeError, AttributeError):
        raise SendError(code) from None
    if not (isinstance(ref, str) and REFERENCE.fullmatch(ref)) or (
            payload['has_file'] and not (isinstance(token, str) and UPLOAD_TOKEN.fullmatch(token))):
        raise SendError(code)
    return ref, token


def upload_file(base, ref, token, data, progress=lambda pct: None, cancelled=lambda: False):
    """Content-Length is required (the server answers 411 without it). 204 = done; 409 = done too: the file is
    already there (an earlier response was lost, same bytes)."""
    code, _ = _request(f'{base}/v1/feedback/{ref}/file', _Upload(data, progress, cancelled), 'PUT',
                       {'Content-Type': 'application/zip', 'Content-Length': str(len(data)),
                        'Authorization': 'Bearer ' + token, 'User-Agent': 'Arkysuite'})
    if code not in (204, 409):
        raise SendError(code, 'file')


def _report_bytes(job, state):
    try:
        path = make_zip(job['ctx'], job['lang'], job['full'], shots=job.get('shots'))
        state['file'] = path
        with open(path, 'rb') as f:
            data = f.read()
    except SendError:
        raise
    except Exception as e:
        raise FileError() from e
    return data


def deliver(base, job, state, cancelled=lambda: False):
    """Worker thread, no Tk. state is shared with the window: 'accepted' (code, token), 'data', 'file', 'pct'.
    The file is built and read before the text is posted. Once accepted, retries upload the same bytes."""
    data = state.get('data')
    if data is None and job['attach']:
        data = _report_bytes(job, state)
    if cancelled():
        raise Cancelled()
    for again in (bool(state.get('accepted')), False):
        if not state.get('accepted'):
            payload = feedback_payload(job['kind'], job['ctx'], job['summary'], job['text'], job['contact'], job['details'],
                                       data is not None, job.get('nickname', ''))
            accepted = post_feedback(base, payload)
            state['data'] = data
            state['accepted'] = accepted
        ref, token = state['accepted']
        if data is not None:
            try:
                upload_file(base, ref, token, data, lambda pct: state.__setitem__('pct', pct), cancelled)
            except SendError as e:
                if e.code not in (401, 404):
                    raise
                state['accepted'] = None
                if again:
                    continue
                raise
        return ref


def _file_error_text(error):
    message = str(error)
    if isinstance(error, OSError) and error.strerror and error.filename:
        message = f'{error.strerror}: {os.path.basename(os.path.normpath(str(error.filename)))}'
    return _cut(f'{type(error).__name__}: {message}', 100)


def failure_text(error, lang, offered=False):
    """`offered`: the window sends unsure pictures, so it has no checkbox or GitHub link to mention."""
    cause = error.__cause__ if isinstance(error, FileError) else error
    code = error.code if isinstance(error, SendError) else type(cause).__name__
    if code == 0:
        return text('no_connection', lang)
    if code == 429:
        return text('too_many_reports', lang)
    if code == 503:
        return text('shots_paused' if offered else 'reports_paused', lang)
    if isinstance(error, SendError) and error.size is not None:
        return text('shots_too_big' if offered else 'file_too_big', lang, size=f'{max(0.1, error.size / 1_000_000):,.1f}')
    if isinstance(error, FileError) and not offered:
        return text('file_not_made', lang, error=_file_error_text(cause))
    return text('shots_not_sent' if offered else 'not_sent_code', lang, code=code)


def rgb(color):
    color = color.lstrip('#')
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    return '#' + ''.join(f'{round(x + (y - x) * t):02x}' for x, y in zip(rgb(a), rgb(b)))


def _dark(colors):
    r, g, b = rgb(colors['bg'])
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255 < 0.5


def title_bar(win, colors):
    """The only implementation: ui_style.dark_title_bar and hub.py call it too."""
    try:
        win.update_idletasks()
        hwnd, value = ctypes.windll.user32.GetParent(win.winfo_id()), ctypes.c_int(int(_dark(colors)))
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
        r, g, b = rgb(colors['bg'])
        value = ctypes.c_int(r | g << 8 | b << 16)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(value), ctypes.sizeof(value))
        ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x37)
    except (OSError, AttributeError):
        pass


def _box_data(size, on, fill, edge, mark, bg, bw):
    key = (size, on, fill, edge, mark, bg, bw)
    if key in _boxes:
        return _boxes[key]
    r = size * CORNERS['check'] / 16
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
    """Drawn by hand: the Windows checkbox in tk has a raised black / grey border that cannot be recoloured."""

    def __init__(self, owner, parent, label, var):
        self.owner, self.var, self.enabled, self.hot = owner, var, True, False
        c, px = owner.c, owner.px
        self.frame = tk.Frame(parent, bg=c['bg'], takefocus=1, cursor='hand2', highlightthickness=px(1),
                              highlightbackground=c['bg'], highlightcolor=c['accent'])
        self.frame.check = self
        self.size = px(16)
        ascent = tkfont.Font(root=parent, family=FONT, size=10).metrics('ascent')
        em = parent.winfo_fpixels('1p') * 10
        self.box = tk.Label(self.frame, bg=c['bg'], bd=0)
        self.box.pack(side='left', anchor='n', pady=(max(0, round(1 + ascent - 0.3 * em - self.size / 2)), 0))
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
    """Drawn by hand: the Windows scrollbar in tk cannot be recoloured."""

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
            return
        w, h = c.winfo_width(), c.winfo_height()
        thick = max(2, w // 2)
        y0 = thick / 2 + (h - thick) * self.first
        y1 = max(y0, thick / 2 + (h - thick) * self.last - thick)
        c.create_line(w / 2, y0 + thick / 2, w / 2, y1 + thick / 2, width=thick, capstyle='round',
                      fill=self.hot_color if self.hot or self.grab else self.color)

    def press(self, event):
        h = max(1, self.canvas.winfo_height())
        if not h * self.first <= event.y <= h * self.last:
            self.view('moveto', event.y / h - (self.last - self.first) / 2)
        self.grab = (event.y, self.first)

    def drag(self, event):
        if self.grab:
            y, first = self.grab
            self.view('moveto', first + (event.y - y) / max(1, self.canvas.winfo_height()))


def _round_button(owner, parent, name, label, command, main, chars=0):
    from rounded import RoundButton
    c = owner.c
    if main:
        look = {'fill': c['gold'], 'fore': c['gold_fg'], 'hot': c['gold_hover']}
    else:
        look = {'fill': c['panel'], 'fore': c['fg'], 'edge': c['border'], 'hot': c['hover'], 'ring': c['accent']}
    button = RoundButton(parent, label, (FONT, 10), command, owner.px, chars=chars,
                         behind=parent.cget('bg'), off=(c['panel'], c['border'], mix(c['muted'], c['panel'], 0.3)), **look)
    owner.widgets[name] = button
    return button


def _start(work):
    """Collect garbage on the main thread first: old Tk widgets / variables freed on a worker thread make each
    Tcl call wait for the main thread, up to 1 s each when mainloop is not running (excepthook, tests)."""
    gc.collect()
    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    return thread


class _Viewer:
    """`seen` / `removed`: picture indexes. A picture that fails to open never counts as seen."""
    WIDTH, MIN_WIDTH, CHROME = 640, 240, 210

    def __init__(self, owner, shots, side):
        self.owner, self.shots, self.side, self.index = owner, shots, side, 0
        self.seen, self.removed, self.image = set(), set(), None
        c, px, lang = owner.c, owner.px, owner.lang
        left, top, right, bottom = owner.work_area(owner.owner)
        room = min(right - left - px(owner.WIDTH) - owner.pad - px(16), (bottom - top - px(self.CHROME)) * 16 // 9)
        self.width = max(px(self.MIN_WIDTH), min(px(self.WIDTH), room))
        self.height = self.width * 9 // 16
        self.frame = tk.Frame(owner.win, bg=c['bg'], pady=px(16))
        head = tk.Frame(self.frame, bg=c['bg'])
        head.pack(fill='x', pady=(px(12), px(4)))
        tk.Label(head, text=text('tip_shot_open', lang), bg=c['bg'], fg=c['muted'], font=(FONT, 9)).pack(side='right')
        self.title = owner.label(head, 'shots_title', '')
        self.canvas = tk.Canvas(self.frame, width=self.width, height=self.height, bg=c['bg'], bd=0, takefocus=1, highlightthickness=0)
        self.canvas.pack(anchor='w')
        for key in ('<Button-1>', '<space>', '<Return>'):
            self.canvas.bind(key, lambda e: self.enlarge() or 'break')
        self.edge = c['border']
        for key, edge in (('<FocusIn>', c['accent']), ('<FocusOut>', c['border'])):
            self.canvas.bind(key, lambda e, edge=edge: self.draw(edge))
        owner.widgets['shot_picture'] = self.canvas
        row = tk.Frame(self.frame, bg=c['bg'])
        row.pack(fill='x', pady=(px(8), 0))
        nav = tk.Frame(row, bg=c['bg'])
        nav.pack(side='right', anchor='n')
        if len(shots) > 1:
            owner.button(nav, 'shot_prev', '‹', lambda: self.show(self.index - 1)).pack(side='left')
            self.count = tk.Label(nav, bg=c['bg'], fg=c['fg'], font=(FONT, 10))
            self.count.pack(side='left', padx=px(8))
            owner.widgets['shot_count'] = self.count
            owner.button(nav, 'shot_next', '›', lambda: self.show(self.index + 1)).pack(side='left', padx=(0, px(8)))
        words = [text(key, lang) for key in ('shot_remove', 'shot_add')]
        self.toggle = owner.button(nav, 'shot_remove', words[0], self.toggle_removed, chars=max(map(len, words)))
        self.toggle.pack(side='left')
        self.why = owner.label(row, 'shot_why', '', wrap=self.width - px(250))
        owner.label(self.frame, 'shots_note', text('shots_note', lang), fg=c['muted'], font=(FONT, 9), pady=(px(8), 0),
                    wrap=self.width)

    def place(self, shown):
        if not shown:
            self.frame.pack_forget()
        elif not self.frame.winfo_manager():
            padx = (self.owner.pad, 0) if self.side == 'left' else (0, self.owner.pad)
            self.frame.pack(side=self.side, fill='y', padx=padx, before=self.owner.body)
            self.show(self.index)

    def show(self, index):
        self.index = index % len(self.shots)
        try:
            self.image = tk.PhotoImage(master=self.canvas, data=self.shots[self.index].view(self.width, self.height))
            if self.image.width() > self.width or self.image.height() > self.height:
                raise ValueError('picture larger than its frame')
            self.seen.add(self.index)
        except Exception:
            self.image = None
        self.draw()
        self.owner.update_controls()

    def draw(self, edge=None):
        from rounded import CONTROL_RADIUS, rounded_picture
        self.edge = edge or self.edge
        c, lang, gone = self.owner.c, self.owner.lang, self.index in self.removed
        middle = self.width // 2, self.height // 2
        frame = tk.PhotoImage(master=self.canvas, width=self.width, height=self.height)
        frame.put(c['panel'], to=(0, 0, self.width, self.height))
        if self.image is not None:
            frame.tk.call(frame, 'copy', self.image, '-to', (self.width - self.image.width()) // 2, (self.height - self.image.height()) // 2)
        self.face = rounded_picture(frame, self.owner.px(CONTROL_RADIUS), c['bg'], self.edge)
        self.canvas.delete('all')
        self.canvas.create_image(0, 0, anchor='nw', image=self.face)
        if self.image is None:
            self.canvas.create_text(*middle, text=text('shots_failed', lang), fill=c['bad'], font=(FONT, 10),
                                    width=self.width - self.owner.px(24))
        if gone:
            self.canvas.create_rectangle(0, 0, self.width, self.height, fill=c['bg'], outline='', stipple='gray75')
        self.canvas.configure(cursor='arrow' if self.image is None else 'hand2')
        self.title.configure(text=text('shots_title', lang, n=len(self.kept())))
        self.why.configure(text=self.shots[self.index].label, fg=c['muted'] if gone else c['fg'])
        if len(self.shots) > 1:
            self.count.configure(text=f'{self.index + 1}/{len(self.shots)}')
        self.toggle.configure(text=text('shot_add' if gone else 'shot_remove', lang))

    def toggle_removed(self):
        self.removed ^= {self.index}
        self.owner.show_status('')
        self.draw()
        self.owner.update_controls()

    def kept(self):
        return [shot for i, shot in enumerate(self.shots) if i not in self.removed]

    def ready(self):
        return len(self.seen | self.removed) == len(self.shots)

    def set_enabled(self, enabled):
        self.toggle.configure(state='normal' if enabled else 'disabled')

    def enlarge(self):
        if self.image is not None:
            self.owner.enlarge(self.shots[self.index], self.shots[self.index].label)


class ReportWindow:
    """`colors`: use only keys that both Skin.colors and hub.PALETTES have: bg, panel, hover, fg, muted, border,
    accent, bad."""
    WIDTH = 520
    ENTER_WAIT = 0.6
    CLICK_WAIT = 0.6
    PREVIEW = 160, 90
    DETAILS_LINES = 7
    SHORT_DETAILS = 4
    WHAT_LINES, IDEA_LINES = 4, 4

    def __init__(self, parent, kind, ctx, colors, lang, shots=None, run_id=None):
        self.kind, self.base_ctx, self.ctx, self.c, self.lang = kind, ctx, ctx, colors, lang
        self.shots, self.offered = list(shots or ())[:MAX_SHOTS], bool(shots)
        self.selected_run, self.active_run, self.run_items = run_id, None, []
        self.run_menu = self.run_box = self.run_arrow = None
        self.run_enabled = True
        self.load_seq = 0
        if kind == 'bug' and not self.offered and callable(ctx.get('list_runs')) and callable(ctx.get('for_run')):
            try:
                items, default_id = ctx['list_runs'](lang, include_id=run_id)
            except Exception:
                items, default_id = [], None
            self.run_items = list(items or ())
            if run_id and any(rid == run_id for rid, _ in self.run_items):
                self.active_run = run_id
                self.ctx = ctx['for_run'](run_id)
            else:
                self.selected_run = None
                self.active_run = default_id
                self.ctx = ctx['for_run'](None)
        self.viewer, self.shots_done, self.settled = None, self.ctx.get('shots_done'), False
        self.game_shots, self.preview, self.big = [], None, None
        self.scale = parent.winfo_fpixels('1i') / 96
        self.on_accent = colors['accent_fg']
        self.pad = self.px(20)
        self.inner = self.px(self.WIDTH) - 2 * self.pad
        self.widgets, self.main, self.body = {}, None, None
        self.url = self.file = self.ref = None
        self.accepted = self.data = None
        self.state, self.is_sending = {}, False
        self.busy_job = self.file_job = self.send_job = self.load_job = None
        self.cancel = threading.Event()
        self.picture_check = self.busy_note = None
        self.details = details_text(self.ctx, lang) if kind == 'bug' else ''
        owner = parent.winfo_toplevel()
        self.owner, self._ready = owner, False
        self.win = tk.Toplevel(owner, bg=colors['bg'])
        self.win.report = self
        self.win.withdraw()
        self.win.title(text('title_' + kind, lang))
        self.win.resizable(False, False)
        self.win.transient(owner)
        self.win.protocol('WM_DELETE_WINDOW', self.close)
        self.win.bind('<Destroy>', self.destroyed)
        self.win.bind('<Escape>', lambda e: self.close())
        self.win.bind('<Return>', self.enter)
        self.win.bind('<KeyRelease-Return>', self.enter_up)
        self.enter_down, self.enter_up_time = False, None
        self.attach = tk.BooleanVar(self.win, True)
        self.pictures = tk.BooleanVar(self.win, callable(ctx.get('game_pictures')) and not callable(ctx.get('load_shots')))
        self.main_panel()
        title_bar(self.win, colors)
        self.keep_on_screen()
        self.win.update_idletasks()
        left, top, right, bottom = self.work_area(owner)
        bar = self.px(40)
        w, h = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
        x = owner.winfo_rootx() + (owner.winfo_width() - w) // 2
        y = owner.winfo_rooty() + (owner.winfo_height() - h) // 3
        x, y = max(left, min(x, right - w)), max(top, min(y, bottom - h - bar))
        self.win.geometry(f'+{x}+{y}')
        self.win.deiconify()
        self._ready = True
        self.win.focus_set()
        self.widgets['summary' if kind == 'bug' else 'idea'].focus_set()
        self.opened = time.monotonic()

    def px(self, n):
        return max(1, int(round(n * self.scale)))

    def enlarge(self, shot, title):
        """Clicks in the first CLICK_WAIT seconds are ignored, so a double click does not close it at once."""
        left, top, right, bottom = self.work_area(self.win if self.win.winfo_ismapped() else self.owner)
        room_w, room_h = right - left - self.px(16), bottom - top - self.px(40)
        if self.big is not None and self.big.winfo_exists():
            self.big.destroy()
        self.big = big = tk.Toplevel(self.win, bg=self.c['bg'])
        big.withdraw()
        big.title(title)
        big.resizable(False, False)
        big.transient(self.win)
        big.image = tk.PhotoImage(master=big, data=shot.view(room_w, room_h))
        tk.Label(big, image=big.image, bg=self.c['bg'], bd=0, cursor='hand2').pack()
        big.bind('<Escape>', lambda e: big.destroy())
        big.bind('<Button-1>', lambda e: time.monotonic() - big.opened >= self.CLICK_WAIT and big.destroy())
        title_bar(big, self.c)
        big.geometry(f'+{left + max(0, room_w - big.image.width()) // 2}+{top + max(0, room_h - big.image.height()) // 2}')
        big.deiconify()
        big.focus_set()
        big.opened = time.monotonic()

    @staticmethod
    def work_area(widget):
        """Returns (left, top, right, bottom) of the monitor work area; the whole virtual screen if unknown."""
        class Info(ctypes.Structure):
            _fields_ = [('size', wintypes.DWORD), ('full', wintypes.RECT), ('work', wintypes.RECT), ('flags', wintypes.DWORD)]
        try:
            user32 = ctypes.WinDLL('user32')
            user32.MonitorFromWindow.restype = ctypes.c_void_p
            monitor = user32.MonitorFromWindow(wintypes.HWND(widget.winfo_id()), 2)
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

    def new_body(self):
        if self.body is not None:
            self.body.destroy()
        self.widgets, self.main = {}, None
        self.body = tk.Frame(self.win, bg=self.c['bg'], padx=self.pad, pady=self.px(16))
        self.body.pack(fill='both', expand=True)
        tk.Frame(self.body, bg=self.c['bg'], width=self.inner, height=1).pack()
        return self.body

    def label(self, parent, name, value, fg=None, font=(FONT, 10), pady=(0, 0), wrap=None):
        bg = parent.cget('bg')
        w = tk.Label(parent, text=value, bg=bg, fg=fg or self.c['fg'], font=font, justify='left', anchor='w',
                     wraplength=wrap or self.inner)
        w.pack(fill='x', anchor='w', pady=pady)
        self.widgets[name] = w
        return w

    def button(self, parent, name, label, command, main=False, chars=0):
        b = _round_button(self, parent, name, label, command, main, chars)
        if main:
            self.main = b
        return b

    def box(self, parent, radius):
        from rounded import RoundBox
        c = self.c
        box = RoundBox(parent, c['bg'], c['panel'], c['border'], self.px, radius)

        def follow(widget):
            widget.bind('<FocusIn>', lambda e: box.set_edge(c['accent']), add='+')
            widget.bind('<FocusOut>', lambda e: box.set_edge(c['border']), add='+')
        box.follow = follow
        return box

    def link(self, parent, name, label, command):
        c = self.c
        w = tk.Label(parent, text=label, bg=parent.cget('bg'), fg=c['accent'], font=(FONT, 9, 'underline'), cursor='hand2',
                     takefocus=1, highlightthickness=self.px(1), highlightbackground=parent.cget('bg'),
                     highlightcolor=c['accent'])
        for key in ('<Button-1>', '<space>', '<Return>'):
            w.bind(key, lambda e: command() or 'break')
        self.widgets[name] = w
        return w

    def field(self, parent, name, title, limit, lines=1, hint=None):
        """`hint` is a label laid over the field, never part of the text that is sent."""
        from rounded import CONTROL_RADIUS
        c, px = self.c, self.px
        self.label(parent, name + '_label', title, pady=(px(12), px(4)))
        box = self.box(parent, CONTROL_RADIUS)
        box.pack(fill='x')
        left, top = px(8) + 1 - box.inset, px(6) + 1 - box.inset
        style = dict(font=(FONT, 10), bg=c['panel'], fg=c['fg'], relief='flat', bd=0, highlightthickness=0,
                     insertbackground=c['fg'], selectbackground=c['accent'], selectforeground=self.on_accent)
        if lines == 1:
            var = tk.StringVar(self.win)
            w = tk.Entry(box, textvariable=var, **style)
            var.trace_add('write', lambda *a: len(var.get()) > limit and var.set(var.get()[:limit]))
            w.var = var
            w.pack(fill='x', padx=px(8) + 1, pady=px(5) + 1)
        else:
            w = tk.Text(box, height=lines, width=1, wrap='word', padx=left, pady=top, undo=True,
                        inactiveselectbackground=c['hover'], **style)
            bar = tk.Canvas(box, width=px(10), height=1, bg=c['panel'], highlightthickness=0, bd=0)
            scroll = _Scroll(bar, w.yview, mix(c['panel'], c['muted'], 0.45), mix(c['panel'], c['muted'], 0.8))
            w.configure(yscrollcommand=scroll.set)
            bar.pack(side='right', fill='y', padx=(0, px(2) + 1), pady=px(3) + 1)
            w.pack(side='left', fill='both', expand=True, padx=(box.inset, 0), pady=box.inset)
            tip = None
            if hint:
                tip = tk.Label(box, text=hint, bg=c['panel'], fg=c['hint'], font=(FONT, 10), justify='left', anchor='nw',
                               padx=0, pady=0, bd=0, wraplength=self.inner - px(30), cursor='xterm')
                tip.bind('<Button-1>', lambda e: w.focus_set())
                self.widgets[name + '_hint'] = tip

            def changed(event=None):
                if not w.edit_modified():
                    return
                if len(w.get('1.0', 'end-1c')) > limit:
                    w.delete(f'1.0 + {limit} chars', 'end')
                w.edit_modified(False)
                show_tip()

            def show_tip():
                if tip is not None:
                    if w.get('1.0', 'end-1c'):
                        tip.place_forget()
                    else:
                        tip.place(in_=w, x=left, y=top)
            w.bind('<<Modified>>', changed)
            w.bind('<Tab>', lambda e: w.tk_focusNext().focus_set() or 'break')
            w.bind('<Shift-Tab>', lambda e: w.tk_focusPrev().focus_set() or 'break')
            show_tip()
        box.follow(w)
        self.widgets[name] = w
        need = tk.Label(parent, text='', bg=c['bg'], fg=c['bad'], font=(FONT, 9), justify='left', anchor='w',
                        wraplength=self.inner)
        need.box = box
        self.widgets[name + '_need'] = need
        return w

    def value(self, name):
        w = self.widgets.get(name)
        if w is None:
            return ''
        return w.get('1.0', 'end-1c') if isinstance(w, tk.Text) else w.get()

    def enter(self, event=None):
        """Ignore Enter in multi-line fields, key auto-repeat, and the first ENTER_WAIT seconds (the Enter from the
        error prompt must not press Send before the player has read anything)."""
        from rounded import RoundButton
        if event is not None:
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
        if isinstance(focus, tk.Text):
            return
        target = focus if isinstance(focus, RoundButton) else self.main
        if target is not None and target.winfo_exists() and str(target.cget('state')) != 'disabled':
            target.invoke()

    def enter_up(self, event=None):
        self.enter_down = False
        self.enter_up_time = getattr(event, 'time', None)

    def close(self):
        self.cancel.set()
        for job in (self.busy_job, self.file_job, self.send_job, self.load_job):
            if job:
                try:
                    self.win.after_cancel(job)
                except tk.TclError:
                    pass
        self.busy_job = self.file_job = self.send_job = self.load_job = None
        if _windows.get(self.ctx.get('key')) is self.win:
            del _windows[self.ctx.get('key')]
        try:
            self.win.destroy()
        except tk.TclError:
            pass

    def destroyed(self, event):
        """Tell the tool which pictures were sent or removed however the window goes away (accepted text = sent)."""
        if event.widget is self.win:
            self.cancel.set()
            self.settle_shots(self.data is not None or self.state.get('data') is not None)

    def settle_shots(self, sent):
        if self.viewer is None or self.settled:
            return
        self.settled = True
        if callable(self.shots_done):
            kept = [shot.id for shot in self.viewer.kept()]
            self.shots_done(kept if sent and self.with_pictures() else [],
                            [shot.id for shot in self.viewer.shots if shot.id not in kept])

    def main_panel(self):
        c, px = self.c, self.px
        body = self.new_body()
        bug = self.kind == 'bug'
        if not bug:
            self.label(body, 'intro', text('intro_idea', self.lang), pady=(px(4), 0))
        else:
            have, latest = self.ctx.get('version', ''), _call(self.ctx, 'latest')
            if version_tuple(latest) and version_tuple(latest) > version_tuple(have):
                from rounded import BOX_RADIUS
                box = self.box(body, BOX_RADIUS)
                box.pack(fill='x', pady=(px(4), 0))
                line = tk.Frame(box, bg=c['panel'])
                line.pack(fill='x', padx=px(12) + 1, pady=px(8) + 1)
                self.button(line, 'download', text('download', self.lang),
                            lambda: open_link(RELEASES_URL)).pack(side='right', anchor='center', padx=(px(10), 0))
                self.label(line, 'old_version', text('old_version', self.lang, have=have, latest=latest.lstrip('vV')),
                           wrap=self.inner - px(130), pady=0).pack(side='left', fill='x', expand=True)
            summary = self.field(body, 'summary', text('summary', self.lang), MAX_SUMMARY)
            if self.offered:
                summary.var.set(text('shots_summary', self.lang))
            self.field(body, 'what', text('what', self.lang), MAX_TEXT, self.WHAT_LINES, text('what_hint', self.lang))
            self.file_part(body)
        if not bug:
            self.field(body, 'idea', text('idea_box', self.lang), MAX_TEXT, self.IDEA_LINES)
        pair = tk.Frame(body, bg=c['bg'])
        pair.pack(fill='x')
        pair.columnconfigure(0, weight=1)
        pair.columnconfigure(1, weight=1)
        left_col = tk.Frame(pair, bg=c['bg'])
        left_col.grid(row=0, column=0, sticky='ew', padx=(0, px(6)))
        right_col = tk.Frame(pair, bg=c['bg'])
        right_col.grid(row=0, column=1, sticky='ew', padx=(px(6), 0))
        contact = self.field(left_col, 'contact', text('contact', self.lang), MAX_CONTACT)
        saved_email = load_email()
        if saved_email:
            contact.var.set(saved_email)
        nick = self.field(right_col, 'nickname', text('nickname', self.lang), MAX_NICKNAME)
        saved_nick = load_nickname()
        if saved_nick:
            nick.var.set(saved_nick)
        self.label(body, 'private_note', text('private_note' if bug else 'private_note_idea', self.lang), fg=c['muted'],
                   font=(FONT, 9), pady=(px(8), 0))
        self.status = self.label(body, 'status', '', font=(FONT, 9), pady=(px(10), 0))
        self.status.pack_forget()
        row = tk.Frame(body, bg=c['bg'])
        row.pack(fill='x', pady=(px(16), 0))
        look = self.label(body, 'shots_look', '', font=(FONT, 9))
        look.pack_forget()
        look.row = row
        if not self.offered:
            self.link(row, 'github', text('github_' + self.kind, self.lang), self.github).pack(side='left', anchor='w')
        cancel = self.button(row, 'cancel', text('cancel', self.lang), self.close)
        cancel.pack(side='right')
        send = self.button(row, 'send', text('send', self.lang), self.send, main=True)
        send.pack(side='right', padx=(0, px(8)))
        send.lower(cancel)
        if self.offered:
            self.viewer = _Viewer(self, self.shots, 'left')
            self.viewer.frame.lower(body)
            self.viewer.place(True)
        self.update_controls()

    def file_part(self, body):
        c, px = self.c, self.px
        part = tk.Frame(body, bg=c['bg'])
        part.pack(fill='x', pady=(px(12), 0))
        if self.run_items:
            self.run_part(part)
        self.details_part(part)
        note = tk.Label(part, text=text('attach_note', self.lang), bg=c['bg'], fg=c['muted'], font=(FONT, 9),
                        justify='left', anchor='w', wraplength=self.inner - px(26))
        note.pack(fill='x', anchor='w', padx=(px(26), 0), after=self.widgets['attach'].master)
        self.widgets['attach_note'] = note
        drafts, game = callable(self.ctx.get('load_shots')), callable(self.ctx.get('game_pictures'))
        if not self.offered and (drafts or game):
            self.picture_check = _Check(self, part, text('file_drafts' if drafts else 'file_pictures', self.lang), self.pictures)
            self.picture_check.frame.pack(fill='x', pady=(px(6), 0))
            self.widgets['file_pictures'] = self.picture_check.frame
            if game and not drafts:
                self.load_game_pictures()
        for var in (self.attach, self.pictures):
            var.trace_add('write', lambda *a: self.choice_changed())
        self.busy_note = tk.Label(part, text=text('file_busy', self.lang), bg=c['bg'], fg=c['muted'], font=(FONT, 9),
                                  justify='left', anchor='w', wraplength=self.inner)
        self.widgets['file_busy'] = self.busy_note
        self.watch_busy()

    def run_label_for(self, run_id):
        for rid, label in self.run_items:
            if rid == run_id:
                return label
        return self.run_items[0][1] if self.run_items else ''

    def _draw_chevron(self, opened=False):
        if self.run_arrow is None or not self.run_arrow.winfo_exists():
            return
        cv, px, c = self.run_arrow, self.px, self.c
        cv.delete('all')
        w, h = int(cv.cget('width')), int(cv.cget('height'))
        dx, dy = px(4), px(2)
        cx, cy = w / 2, h / 2
        pts = (cx - dx, cy + dy, cx, cy - dy, cx + dx, cy + dy) if opened else (cx - dx, cy - dy, cx, cy + dy, cx + dx, cy - dy)
        cv.create_line(*pts, fill=c['muted'], width=max(1, px(1.3)), capstyle='round', joinstyle='round')

    def run_part(self, part):
        from rounded import CONTROL_RADIUS
        c, px = self.c, self.px
        lbl = tk.Label(part, text=text('run_label', self.lang), bg=c['bg'], fg=c['fg'], font=(FONT, 10),
                       anchor='w', justify='left')
        lbl.pack(fill='x', anchor='w', pady=(0, px(4)))
        self.widgets['run_label'] = lbl
        box = self.box(part, CONTROL_RADIUS)
        box.pack(fill='x', pady=(0, px(8)))
        self.run_box = box
        row = tk.Frame(box, bg=c['panel'], cursor='hand2')
        row.pack(fill='x', padx=px(8) + 1, pady=px(5) + 1)
        val = tk.Label(row, text=self.run_label_for(self.active_run), bg=c['panel'], fg=c['fg'],
                       font=(FONT, 9), anchor='w', justify='left', cursor='hand2', takefocus=1,
                       highlightthickness=0, bd=0)
        val.pack(side='left', fill='x', expand=True)
        arrow = tk.Canvas(row, width=px(14), height=px(12), bg=c['panel'], highlightthickness=0, bd=0, cursor='hand2')
        arrow.pack(side='right', padx=(px(6), 0))
        self.run_arrow = arrow
        self.widgets['run_picker'] = val
        self._draw_chevron(False)
        box.follow(val)
        for widget in (row, val, arrow):
            widget.bind('<Button-1>', lambda e: self.open_run_menu() or 'break')
        val.bind('<space>', lambda e: self.open_run_menu() or 'break')
        val.bind('<Return>', lambda e: self.open_run_menu() or 'break')

    def open_run_menu(self):
        if not self.run_enabled or not self.run_items or self.run_box is None:
            return
        from flat_menu import FlatMenu
        c = self.c
        if self.run_menu is None:
            self.run_menu = FlatMenu(self.win, tearoff=0, bd=0)
        menu = self.run_menu
        menu.config(bg=c['panel'], fg=c['fg'], activebackground=c['hover'], activeforeground=c['fg'],
                    disabledforeground=c.get('disabled', c['muted']), border=mix(c['panel'], c['fg'], 0.28))
        menu.delete(0, 'end')
        for rid, label in self.run_items:
            mark = '✓ ' if rid == self.active_run else '    '
            menu.add_command(label=f'{mark}{label}', command=lambda r=rid: self.select_run(r))
        x = self.run_box.winfo_rootx()
        y = self.run_box.winfo_rooty() + self.run_box.winfo_height() + self.px(2)
        w = self.run_box.winfo_width()
        self._draw_chevron(True)
        try:
            menu.tk_popup(x, y, width=w if w > 1 else None)
        finally:
            try:
                menu.grab_release()
            except tk.TclError:
                pass
            self._draw_chevron(False)

    def select_run(self, run_id, base_ctx=None):
        if base_ctx is not None:
            self.base_ctx = base_ctx
            if callable(base_ctx.get('list_runs')):
                try:
                    items, default_id = base_ctx['list_runs'](self.lang, include_id=run_id)
                except Exception:
                    items, default_id = self.run_items, self.active_run
                self.run_items = list(items or ())
                if not (run_id and any(rid == run_id for rid, _ in self.run_items)):
                    run_id = default_id
        self.selected_run = run_id
        self.active_run = run_id
        picker = self.widgets.get('run_picker')
        if picker is not None and picker.winfo_exists():
            picker.configure(text=self.run_label_for(run_id))
        if callable(self.base_ctx.get('for_run')):
            self.ctx = self.base_ctx['for_run'](run_id)
        else:
            self.ctx = self.base_ctx
        self.refresh_details(self.ctx)

    def load_game_pictures(self):
        if self.load_job:
            self.win.after_cancel(self.load_job)
        self.load_seq += 1
        seq = self.load_seq
        work, result = self.ctx['game_pictures'], {}

        def load():
            try:
                result['shots'] = list(work() or ())
            except Exception:
                result['shots'] = []
        self.load_job = self.win.after(20, self.game_pictures_loaded, _start(load), result, seq)
        self.update_controls()

    def game_pictures_loaded(self, thread, result, seq=None):
        if seq is not None and seq != self.load_seq:
            return
        self.load_job = None
        if thread.is_alive():
            self.load_job = self.win.after(50, self.game_pictures_loaded, thread, result, seq)
            return
        self.game_shots = result.get('shots', [])
        had_preview = self.preview is not None
        if self.preview is not None:
            self.preview.destroy()
            self.preview = None
        if self.game_shots:
            self.stop_picture(self.game_shots[0])
        self.place_preview()
        if had_preview and self.preview is None and self._ready:
            self.keep_on_screen()
        self.update_controls()

    def stop_picture(self, shot):
        c, px = self.c, self.px
        try:
            image = tk.PhotoImage(master=self.win, data=shot.view(*map(px, self.PREVIEW)))
        except Exception:
            return
        from rounded import CONTROL_RADIUS, rounded_picture
        self.preview = tk.Frame(self.picture_check.frame.master, bg=c['bg'])
        picture = tk.Label(self.preview, bg=c['bg'], bd=0, cursor='hand2', takefocus=1, highlightthickness=0)
        picture.faces = [rounded_picture(image, px(CONTROL_RADIUS), c['bg'], c[edge]) for edge in ('border', 'accent')]
        picture.configure(image=picture.faces[0])
        for key, face in zip(('<FocusOut>', '<FocusIn>'), picture.faces):
            picture.bind(key, lambda e, face=face: picture.configure(image=face))
        picture.pack(side='left', anchor='n')
        for key in ('<Button-1>', '<space>', '<Return>'):
            picture.bind(key, lambda e: self.enlarge(shot, text('game_picture', self.lang)) or 'break')
        note = self.label(self.preview, 'stop_picture_note', text('stop_picture', self.lang, n=len(self.game_shots)),
                          fg=c['muted'], font=(FONT, 9), wrap=self.inner - px(26 + 12) - image.width())
        note.pack_configure(side='left', anchor='n', padx=(px(12), 0))
        self.widgets['stop_picture'] = picture

    def place_preview(self):
        if self.preview is None:
            return
        self.show_preview(self.with_pictures())
        if self._ready:
            self.keep_on_screen()

    def show_preview(self, shown):
        if self.preview is None or shown == bool(self.preview.winfo_manager()):
            return
        if shown:
            self.preview.pack(fill='x', anchor='w', padx=(self.px(26), 0), pady=(self.px(4), 0), after=self.picture_check.frame)
        else:
            self.preview.pack_forget()

    def with_pictures(self):
        return bool(self.attach.get() and (self.offered or self.pictures.get()))

    def choice_changed(self):
        load, want = self.ctx.get('load_shots'), self.with_pictures()
        if self.viewer is not None:
            self.viewer.place(want)
            self.keep_on_screen()
        elif callable(load):
            if want and self.load_job is None:
                result = {}

                def work():
                    try:
                        result['shots'] = list(load() or ())[:MAX_SHOTS]
                    except Exception as e:
                        result['error'] = e
                self.load_job = self.win.after(100, self.shots_loaded, _start(work), result)
            if self.load_job:
                self.show_status(text('shots_preparing', self.lang) if want else '')
        else:
            self.place_preview()
        self.update_controls()

    def shots_loaded(self, thread, result):
        self.load_job = None
        if thread.is_alive():
            self.load_job = self.win.after(100, self.shots_loaded, thread, result)
            return
        want = self.with_pictures()
        if want:
            self.show_status('')
        if result.get('shots'):
            self.viewer = _Viewer(self, result['shots'], 'right')
            self.viewer.place(want)
            self.keep_on_screen()
        elif want:
            self.pictures.set(False)
            self.show_status(text('shots_failed' if 'error' in result else 'shots_empty', self.lang), bad=True)
        self.update_controls()

    def pictures_unseen(self):
        if not self.with_pictures():
            return False
        return not self.viewer.ready() if self.viewer is not None else self.load_job is not None

    def update_controls(self):
        """Once the text is accepted ('data'), what is sent can no longer change."""
        send, look = self.widgets.get('send'), self.widgets.get('shots_look')
        if send is None or not send.winfo_exists():
            return
        unseen, fixed = self.pictures_unseen(), self.data is not None
        off, free = self.is_sending or unseen, not (self.is_sending or fixed)
        if off != (str(send.cget('state')) == 'disabled'):
            send.configure(state='disabled' if off else 'normal')
        if 'attach' in self.widgets:
            self.widgets['attach'].check.set_enabled(free and not self.offered)
            if fixed:
                self.widgets['attach_note'].configure(text=text('file_fixed', self.lang))
        if self.picture_check is not None:
            self.picture_check.set_enabled(free and self.attach.get())
        self.run_enabled = free
        picker = self.widgets.get('run_picker')
        if picker is not None and picker.winfo_exists():
            picker.configure(fg=self.c['fg'] if free else self.c['muted'],
                             cursor='hand2' if free else 'arrow')
            if self.run_arrow is not None and self.run_arrow.winfo_exists():
                self.run_arrow.configure(cursor='hand2' if free else 'arrow')
        if self.viewer is not None:
            self.viewer.set_enabled(free)
        look.configure(text=text('shots_look', self.lang) if unseen else '')
        if self.viewer is None or not self.with_pictures() or (not unseen and self.status.winfo_manager()):
            look.pack_forget()
        elif not look.winfo_manager():
            look.pack(fill='x', anchor='w', pady=(self.px(10), 0), before=look.row)
            self.keep_on_screen()

    def details_part(self, part):
        from rounded import CONTROL_RADIUS
        c, px = self.c, self.px
        row = tk.Frame(part, bg=c['bg'])
        row.pack(fill='x')
        toggle = tk.Label(row, text=text('details_show', self.lang), bg=c['bg'], fg=c['accent'], font=(FONT, 10),
                          cursor='hand2', takefocus=1, highlightthickness=px(1), highlightbackground=c['bg'],
                          highlightcolor=c['accent'])
        toggle.pack(side='right', anchor='n')
        self.widgets['details_toggle'] = toggle
        box = self.box(part, CONTROL_RADIUS)
        view = tk.Text(box, height=self.DETAILS_LINES, width=1, wrap='word', font=(FONT, 9), bg=c['panel'], fg=c['fg'], relief='flat', bd=0,
                       highlightthickness=0, padx=px(8) + 1 - box.inset, pady=px(6) + 1 - box.inset, insertbackground=c['fg'], selectbackground=c['accent'],
                       selectforeground=self.on_accent, inactiveselectbackground=c['hover'], cursor='arrow',
                       takefocus=1)
        view.insert('1.0', self.details)
        view.configure(state='disabled')
        for key, amount, what in (('<Up>', -1, 'units'), ('<Down>', 1, 'units'), ('<Prior>', -1, 'pages'),
                                  ('<Next>', 1, 'pages')):
            view.bind(key, lambda e, n=amount, u=what: view.yview_scroll(n, u) or 'break')
        view.bind('<Home>', lambda e: view.yview_moveto(0) or 'break')
        view.bind('<End>', lambda e: view.yview_moveto(1) or 'break')
        bar = tk.Canvas(box, width=px(10), height=1, bg=c['panel'], highlightthickness=0, bd=0)
        self.scroll = _Scroll(bar, view.yview, mix(c['panel'], c['muted'], 0.45), mix(c['panel'], c['muted'], 0.8))
        view.configure(yscrollcommand=self.scroll.set)
        bar.pack(side='right', fill='y', padx=(0, px(2) + 1), pady=max(px(3) + 1, box.inset))
        view.pack(side='left', fill='both', expand=True, padx=(box.inset, 0), pady=box.inset)
        box.follow(view)
        self.widgets['details_box'] = view
        check = _Check(self, row, text('attach', self.lang), self.attach)
        check.frame.pack(side='left', anchor='n')
        toggle.lift()
        self.widgets['attach'] = check.frame

        def show(event=None):
            opened = not box.winfo_manager()
            if opened:
                box.pack(fill='x', after=self.widgets['attach_note'], pady=(px(6), 0))
            else:
                box.pack_forget()
            toggle.configure(text=text('details_hide' if opened else 'details_show', self.lang))
            self.keep_on_screen()
            return 'break'
        for key in ('<Button-1>', '<space>', '<Return>'):
            toggle.bind(key, show)

    def refresh_details(self, ctx):
        self.ctx = ctx
        if self.kind != 'bug':
            return
        if self.picture_check is not None and callable(ctx.get('game_pictures')):
            self.load_game_pictures()
        self.details = details_text(ctx, self.lang)
        box = self.widgets.get('details_box')
        if box is not None:
            box.configure(state='normal')
            box.delete('1.0', 'end')
            box.insert('1.0', self.details)
            box.configure(state='disabled')

    def keep_on_screen(self):
        self.win.update_idletasks()
        left, top, right, bottom = self.work_area(self.win if self.win.winfo_ismapped() else self.owner)
        bar = self.px(40)
        box = self.widgets.get('details_box')
        box = box if box is not None and box.master.winfo_manager() else None
        text_box = self.widgets.get('what') or self.widgets.get('idea')
        steps = [(box, self.DETAILS_LINES, self.SHORT_DETAILS), (text_box, None, 2), (box, None, 2)]
        for w, normal, _ in steps:
            if w is not None and normal:
                w.configure(height=normal)
        if text_box is not None:
            text_box.configure(height=self.WHAT_LINES if self.kind == 'bug' else self.IDEA_LINES)
        self.show_preview(self.with_pictures())
        self.win.update_idletasks()
        for w, _, short in steps:
            if self.win.winfo_reqheight() + bar <= bottom - top:
                break
            if w is not None:
                w.configure(height=short)
                self.win.update_idletasks()
        else:
            if self.win.winfo_reqheight() + bar > bottom - top:
                self.show_preview(False)
                self.win.update_idletasks()
        h = self.win.winfo_reqheight()
        if self._ready:
            if self.win.winfo_ismapped():
                cur_x, cur_y = self.win.winfo_x(), self.win.winfo_y()
            else:
                parts = re.findall(r'[+-]\d+', self.win.geometry())
                cur_x, cur_y = (int(parts[-2]), int(parts[-1])) if len(parts) >= 2 else (self.win.winfo_x(), self.win.winfo_y())
            x = max(left, min(cur_x, right - self.win.winfo_reqwidth())) if self.viewer is not None else cur_x
            y = max(top, bottom - h - bar) if cur_y + h + bar > bottom else cur_y
            if (x, y) != (cur_x, cur_y):
                self.win.geometry(f'+{x}+{y}')

    def watch_busy(self):
        self.busy_job = None
        if not self.busy_note.winfo_exists():
            return
        was = bool(self.busy_note.winfo_manager())
        show = bool(self.ctx.get('busy_note') and _call(self.ctx, 'busy', False))
        if show and not was:
            self.busy_note.pack(fill='x', anchor='w', pady=(self.px(4), 0))
            if self._ready:
                self.keep_on_screen()
        elif not show and was:
            self.busy_note.pack_forget()
        self.busy_job = self.win.after(1000, self.watch_busy)

    def show_status(self, value, bad=False, after='private_note'):
        if not value:
            self.status.pack_forget()
            return
        room = self.status.winfo_reqheight() if self.status.winfo_manager() else 0
        self.status.configure(text=value, fg=self.c['bad'] if bad else self.c['muted'])
        look = self.widgets.get('shots_look')
        if look is not None and not look.cget('text'):
            look.pack_forget()
        if not room:
            self.status.pack(fill='x', anchor='w', pady=(self.px(10), 0), after=self.widgets[after])
        if self.status.winfo_reqheight() > room:
            self.keep_on_screen()

    def snapshot(self):
        """Read the names to mask here: the tool's functions may need Tk."""
        return dict(self.ctx, names=lambda n=tuple(_names(self.ctx)): n)

    def send(self):
        """Typed text is never cleared. Picture bytes are copied into the job here: the worker must not ask the tool."""
        if self.send_job or self.file_job or self.pictures_unseen():
            return
        bug = self.kind == 'bug'
        need = 'summary' if bug else 'idea'
        for name in ('summary', 'idea'):
            label = self.widgets.get(name + '_need')
            if label is not None:
                label.pack_forget()
        if not self.value(need).strip():
            label = self.widgets[need + '_need']
            label.configure(text=text('need_' + need, self.lang))
            label.pack(fill='x', anchor='w', after=label.box, pady=(self.px(3), 0))
            self.widgets[need].focus_set()
            self.keep_on_screen()
            return
        base = feedback_url()
        if not base:
            self.show_status(text('shots_test_build' if self.offered else 'test_builds_not_sent', self.lang), bad=True)
            return
        attach = bug and bool(self.attach.get())
        kept = self.viewer.kept() if self.viewer is not None and self.with_pictures() else []
        if self.offered and not kept:
            self.show_status(text('shots_none', self.lang), bad=True)
            return
        if self.viewer is None and attach and self.with_pictures():
            kept = self.game_shots
        shots = tuple((shot.arc, shot.data) for shot in kept)
        extra = self.ctx.get('shots_extra')
        if self.viewer is not None and kept and self.data is None and callable(extra):
            try:
                shots += tuple(extra([shot.id for shot in kept]) or ())
            except Exception as e:
                error = FileError()
                error.__cause__ = e
                self.show_failure(error)
                return
        contact = clean_email(self.value('contact'))
        nick = clean_nickname(self.value('nickname'))
        save_email(contact)
        save_nickname(nick)
        job = {'kind': self.kind, 'ctx': self.snapshot(), 'summary': self.value('summary'),
               'text': self.value('what' if bug else 'idea'), 'contact': contact, 'nickname': nick,
               'details': self.details, 'attach': attach, 'shots': shots, 'lang': self.lang,
               'full': _full(self.ctx, self.details) if attach else None}
        self.state = state = {'accepted': self.accepted, 'data': self.data}
        self.cancel = threading.Event()
        cancelled = self.cancel.is_set

        def work():
            try:
                state['ref'] = deliver(base, job, state, cancelled)
            except Exception as e:
                state['error'] = e
        self.set_sending(True)
        self.show_status(text('sending', self.lang))
        self.send_job = self.win.after(100, self.sending, _start(work), state)

    def sending(self, thread, state):
        self.send_job = None
        if self.cancel.is_set():
            return
        if thread.is_alive():
            pct = state.get('pct')
            self.show_status(text('sending', self.lang) if pct is None else text('uploading', self.lang, pct=pct))
            self.send_job = self.win.after(100, self.sending, thread, state)
            return
        self.accepted, self.data = state.get('accepted'), state.get('data')
        self.file = state.get('file') or self.file
        self.set_sending(False)
        if 'ref' in state:
            self.sent_panel(state['ref'])
            self.settle_shots(True)
            return
        self.show_failure(state.get('error'))

    def show_failure(self, error):
        self.show_status(failure_text(error, self.lang, self.offered), bad=True)
        self.widgets['send'].configure(text=text('send_again', self.lang))

    def set_sending(self, sending):
        self.is_sending = sending
        self.update_controls()
        self.widgets['send'].event_generate('<Leave>')

    def sent_panel(self, ref):
        c, px = self.c, self.px
        for job in (self.busy_job, self.load_job):
            if job:
                self.win.after_cancel(job)
        self.busy_job = self.load_job = None
        self.ref = ref
        if self.viewer is not None:
            self.viewer.frame.destroy()
        body = self.new_body()
        self.label(body, 'sent', text('sent', self.lang, id=ref), font=(FONT, 12, 'bold'), pady=(px(4), 0))
        self.label(body, 'sent_note', text('sent_note', self.lang), pady=(px(10), 0))
        self.status = self.label(body, 'status', '', font=(FONT, 9))
        self.status.pack_forget()
        row = tk.Frame(body, bg=c['bg'])
        row.pack(fill='x', pady=(px(18), 0))
        close = self.button(row, 'close', text('close', self.lang), self.close, main=True)
        close.pack(side='right')
        copy = self.button(row, 'copy_id', text('copy_id', self.lang), self.copy_ref)
        copy.pack(side='right', padx=(0, px(8)))
        copy.lower(close)
        check = self.button(row, 'check_status', text('check_status', self.lang), self.check_status)
        check.pack(side='right', padx=(0, px(8)))
        check.lower(copy)
        self.win.update_idletasks()
        self.widgets['close'].focus_set()

    def copy_ref(self):
        copy_text(self.win, self.ref)
        self.widgets['copy_id'].configure(text=text('copied', self.lang))

    def check_status(self):
        opened = open_status_page(self.win, self.ref)
        self.show_status('' if opened else text('no_browser_link_copied', self.lang), bad=True, after='sent_note')

    def github(self):
        """The file is built on a worker thread: the Secret Shop selftest takes a few seconds."""
        if self.send_job or self.file_job:
            return
        if self.kind != 'bug' or not self.attach.get():
            self.open_github(None)
            return
        details, snapshot, lang, result = _full(self.ctx, self.details), self.snapshot(), self.lang, {}

        def work():
            try:
                result['path'] = make_zip(snapshot, lang, details, public=True)
            except Exception as e:
                result['error'] = e
        self.set_sending(True)
        self.show_status(text('file_making', self.lang))
        self.file_job = self.win.after(100, self.file_made, _start(work), result)

    def file_made(self, thread, result):
        self.file_job = None
        if self.cancel.is_set() or not self.win.winfo_exists():
            return
        if thread.is_alive():
            self.file_job = self.win.after(100, self.file_made, thread, result)
            return
        self.set_sending(False)
        self.file = result.get('path') or self.file
        left_out = self.with_pictures() and (self.viewer is not None or self.game_shots)
        self.open_github(result.get('path'), text('github_no_shots', self.lang) if left_out else '')
        error = result.get('error')
        if error is not None:
            self.show_status(text('file_failed', self.lang, error=_file_error_text(error)), bad=True)

    def open_github(self, path, note=''):
        bug = self.kind == 'bug'
        self.url = github_link(self.kind, self.ctx, self.details if bug else None, self.value('summary'))
        self.show_status(note)
        if bug:
            copy_text(self.win, _full(self.ctx, self.details) if path else self.details)
        opened = open_link(self.url)
        if path:
            reveal(path)
        if not opened:
            copy_text(self.win, self.url)
            self.show_status('\n'.join(x for x in (text('no_browser_link_copied', self.lang), note) if x), bad=True)


def window(key):
    win = _windows.get(key)
    try:
        return win if win is not None and win.winfo_exists() else None
    except tk.TclError:
        return None


def open_report(parent, kind, ctx, colors, lang, error=None, shots=None, run_id=None):
    """One window per tool: a same-kind form is raised with its text kept, otherwise it is replaced.
    `error`: used while ctx['last_error']() is empty. `shots` ('bug' only) are ignored if a report window is
    already open (win.report.offered stays False). `run_id`: pre-selects a run when the tool supports list_runs/for_run."""
    kind = 'idea' if kind == 'idea' else 'bug'
    if error:
        first = ctx.get('last_error')
        ctx = dict(ctx, last_error=lambda: (_call({'f': first}, 'f', '') or '') or error)
    old = window(ctx.get('key'))
    if old is not None:
        rw = old.report
        if rw.kind == kind and 'sent' not in rw.widgets:
            if not (rw.send_job or rw.file_job or rw.data is not None):
                if run_id is not None and callable(ctx.get('for_run')):
                    rw.select_run(run_id, base_ctx=ctx)
                else:
                    rw.refresh_details(ctx)
            old.deiconify()
            old.lift()
            old.focus_force()
            return old
        rw.close()
    win = ReportWindow(parent, kind, ctx, colors, lang, shots if kind == 'bug' else None, run_id=run_id).win
    _windows[ctx.get('key')] = win
    return win


def _hub_blocked(parent):
    try:
        return bool(getattr(parent.winfo_toplevel(), 'blocked', None))
    except (tk.TclError, AttributeError):
        return False


def _today():
    return time.strftime('%Y-%m-%d')


def _mute_path(ctx):
    data = ctx.get('data') if isinstance(ctx, dict) else None
    return os.path.join(data, MUTE_FILE) if data else None


def is_muted_today(ctx):
    path = _mute_path(ctx)
    if not path or not os.path.isfile(path):
        return False
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f).get('day') == _today()
    except (OSError, ValueError, AttributeError):
        return False


def mute_today(ctx):
    path = _mute_path(ctx)
    if not path:
        return
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        part = path + '.part'
        with open(part, 'w', encoding='utf-8') as f:
            json.dump({'day': _today()}, f)
        os.replace(part, path)
    except OSError:
        pass


def prompt_window(key):
    win = _prompts.get(key)
    try:
        return win if win is not None and win.winfo_exists() else None
    except tk.TclError:
        return None


class _ErrorPrompt:
    WIDTH = 440

    def __init__(self, parent, ctx, colors, lang, message, error_text):
        self.parent, self.ctx, self.c, self.lang, self.error_text = parent, ctx, colors, lang, error_text
        self.scale = parent.winfo_fpixels('1i') / 96
        self.on_accent = colors['accent_fg']
        pad = self.px(20)
        inner = self.inner = self.px(self.WIDTH) - 2 * pad
        owner = parent.winfo_toplevel()
        self.win = tk.Toplevel(owner, bg=colors['bg'])
        self.win.prompt = self
        self.win.withdraw()
        self.win.title(ctx.get('tool', 'Arkysuite'))
        self.win.resizable(False, False)
        self.win.transient(owner)
        self.win.protocol('WM_DELETE_WINDOW', self.close)
        self.win.bind('<Escape>', lambda e: self.close())
        self.dont_ask = tk.BooleanVar(self.win, False)
        self.widgets = {}

        body = tk.Frame(self.win, bg=colors['bg'], padx=pad, pady=self.px(16))
        body.pack(fill='both', expand=True)
        tk.Frame(body, bg=colors['bg'], width=inner, height=1).pack()
        lbl = tk.Label(body, text=message, bg=colors['bg'], fg=colors['fg'], font=(FONT, 10),
                       justify='left', anchor='w', wraplength=inner)
        lbl.pack(fill='x', anchor='w')
        self.widgets['message'] = lbl
        chk = _Check(self, body, text('dont_ask_today', lang), self.dont_ask)
        chk.frame.pack(fill='x', anchor='w', pady=(self.px(14), 0))
        self.widgets['dont_ask'] = chk.frame

        row = tk.Frame(body, bg=colors['bg'])
        row.pack(fill='x', pady=(self.px(16), 0))
        close_btn = _round_button(self, row, 'close', text('close', lang), self.close, False)
        close_btn.pack(side='right')
        report_btn = _round_button(self, row, 'report', text('btn_report', lang), self.report, True)
        report_btn.pack(side='right', padx=(0, self.px(8)))
        report_btn.lower(close_btn)

        title_bar(self.win, colors)
        self.win.update_idletasks()
        left, top, right, bottom = ReportWindow.work_area(owner)
        bar = self.px(40)
        w, h = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
        x = owner.winfo_rootx() + (owner.winfo_width() - w) // 2
        y = owner.winfo_rooty() + (owner.winfo_height() - h) // 3
        x, y = max(left, min(x, right - w)), max(top, min(y, bottom - h - bar))
        self.win.geometry(f'+{x}+{y}')
        self.win.deiconify()
        self.win.focus_set()

    def px(self, n):
        return max(1, int(round(n * self.scale)))

    def _finish(self):
        if self.dont_ask.get():
            mute_today(self.ctx)
        key = self.ctx.get('key')
        if _prompts.get(key) is self.win:
            del _prompts[key]
        try:
            self.win.destroy()
        except tk.TclError:
            pass

    def close(self):
        self._finish()

    def report(self):
        self._finish()
        open_report(self.parent, 'bug', self.ctx, self.c, self.lang, error=self.error_text)


def _open_prompt(parent, ctx, colors, lang, message, error_text):
    win = _ErrorPrompt(parent, ctx, colors, lang, message, error_text).win
    _prompts[ctx.get('key')] = win
    return win


def ask_after_error(parent, ctx, colors, lang, error_text):
    """Never opens while the tool is running on the game. Returns True only if the popup was opened."""
    key = ctx.get('key')
    if is_muted_today(ctx) or _call(ctx, 'busy', False) or _hub_blocked(parent):
        return False
    if prompt_window(key) is not None or window(key) is not None:
        return False
    short = _cut(' '.join(str(error_text or '').split()), 300)
    _open_prompt(parent, ctx, colors, lang, text('ask_error', lang, error=short), error_text)
    return True
