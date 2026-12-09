"""Giao diện cho tool refresh Secret Shop - Epic Seven (Steam)."""
import collections
import ctypes
import glob
import json
import os
import queue
import re
import shutil
import sys
import threading
import time
import traceback
import webbrowser
import tkinter as tk
from tkinter import font as tkfont, messagebox, ttk

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared'))     # phần dùng chung của các tool
import e7bot
import i18n
import numfmt
import planner
import report
from e7bot import ITEMS, GameWindow, Limits, ShopBot, scan_once
from adb_game import BLUESTACKS_CONF, WINDOW_CAPTURE, AdbGame, detect_emulators, enable_bluestacks_adb
from hotkey import Hotkey, HotkeyTaken, parse as parse_hotkey
from hub_link import TOOL_SIZE, VERSION, EmbeddedRoot, remember_topmost, topmost_before
from i18n import t
from ui_style import (PALETTES, THEME_ICON, Expander, IconBar, Placeholder, Skin, Tip, confirm, dark_title_bar,
                      flash_taskbar, mix, play_sound)

SETTINGS = os.path.join(e7bot.DATA, 'settings.json')
TITLE = 'Secret Shop'               # tên cửa sổ, không thêm "E7" (bản tới 2.3: "E7 Secret Shop - Steam")
DEFAULT_HOTKEY = 'ctrl+alt+end'      # End không ra ký tự khi đi với Ctrl+Alt (AltGr), khác với Ctrl+Alt+chữ cái
OLD_DEFAULT_HOTKEY = 'ctrl+alt+s'   # mặc định tới 2.1.0, trùng phím chụp màn hình của Zalo PC: đổi sang mặc định mới
# "Cách bật ADB": mục Giả lập trong README đúng ngôn ngữ đang dùng
EMU_HELP = {'en': 'https://github.com/maiduchung2004/arkysuite/blob/main/secret-shop/README.md#emulators',
            'vi': 'https://github.com/maiduchung2004/arkysuite/blob/main/secret-shop/docs/README.vi.md'
                  '#gi%E1%BA%A3-l%E1%BA%ADp'}

FONT = 'Segoe UI'
# Màu chữ trong nhật ký theo loại dòng (khoá trong bảng màu)
LOG_COLORS = {'time': 'muted', 'info': 'fg', 'buy': 'accent', 'warn': 'warn', 'error': 'bad', 'done': 'ok'}
# Trạng thái lần chạy -> màu chấm trạng thái
STATUS_COLORS = {'idle': 'muted', 'scanning': 'accent', 'running': 'ok', 'pointer': 'warn', 'stopping': 'warn',
                 'paused': 'warn', 'pausing': 'warn', 'wait_minimized': 'warn', 'wait_offscreen': 'warn',
                 'wait_small': 'warn',
                 'done': 'ok', 'failed': 'bad'}

# Ô giới hạn (chữ: 'lim_' + tên). 30/11: bỏ Chạy tối đa / Vàng tối đa / Giữ lại Skystone / Giữ lại vàng khỏi giao diện
# cho gọn (người dùng yêu cầu). 05/12: bỏ ô Skystone tối đa (cùng giới hạn với Refresh tối đa, số Skystone hiện cạnh ô
# refresh); settings.json cũ chỉ có Skystone tối đa thì đổi ra số refresh lúc mở tool.
LIMIT_FIELDS = ['max_refreshes', 'max_covenant', 'max_mystic', 'max_friendship']
BUY_LIMITS = {'covenant': 'max_covenant', 'mystic': 'max_mystic', 'friendship': 'max_friendship'}
UNITS = (('B', 10 ** 9), ('M', 10 ** 6), ('K', 10 ** 3))
THEMES = ['light', 'dark']
# Kích thước vùng hiển thị của game (16:9, đều rộng >= e7bot.MIN_SHARP_W nên ảnh không bị mờ)
# Đóng tool khi bot đang chạy: chờ bot xong thao tác dở dang (popup refresh tới SERVER_TIMEOUT, rồi chờ server tới
# CONNECTION_WAIT) và ghi lịch sử, quá ngần ấy giây thì đóng luôn.
CLOSE_WAIT = e7bot.SERVER_TIMEOUT + e7bot.CONNECTION_WAIT + 15
WINDOW_SIZES = [(960, 540), (1024, 576), (1280, 720), (1600, 900), (1920, 1080)]
DEFAULT_SIZE = (1280, 720)
# Thẻ số liệu bên phải: (tên, khoá chữ tiêu đề hoặc None nếu là tên riêng không dịch)
CARDS = [('time', 'card_time'), ('sky', 'card_sky'), ('covenant', None), ('mystic', None), ('friendship', None)]
CARD_NAMES = {'covenant': 'Covenant', 'mystic': 'Mystic', 'friendship': 'Friendship'}
CARD_ICONS = {'sky': 'skystone', 'covenant': 'covenant', 'mystic': 'mystic', 'friendship': 'friendship'}
UI_ICON_SIZES = (16, 20, 24, 28, 32, 40, 48)   # icon tài nguyên làm sẵn trong assets/ui (build_assets.py)
# Cột bảng lịch sử: (tên, khoá chữ tiêu đề hoặc chữ cố định, độ rộng)
HISTORY_COLUMNS = [('when', 'hist_start', 118), ('min', 'col_min', 44), ('refresh', 'Refresh', 56),
                   ('sky', 'Skystone', 62), ('gold', 'gold', 64), ('cov', 'Cov', 40), ('mys', 'Mys', 40),
                   ('fp', 'FP', 40)]

# Phím tắt dừng: tên phím của Tk -> tên phím của hotkey.py
TK_KEYS = {'Prior': 'page up', 'Next': 'page down', 'Scroll_Lock': 'scroll lock', 'Pause': 'pause',
           'Insert': 'insert', 'Delete': 'delete', 'Home': 'home', 'End': 'end', 'grave': '`', 'space': 'space'}
MODIFIER_KEYSYMS = {'Control_L', 'Control_R', 'Alt_L', 'Alt_R', 'Shift_L', 'Shift_R', 'Win_L', 'Win_R',
                    'Meta_L', 'Meta_R', 'Super_L', 'Super_R', 'Caps_Lock', 'Num_Lock'}
TK_MODIFIERS = (('ctrl', 0x0004), ('alt', 0x20000), ('shift', 0x0001))     # bit trong event.state của Tk trên Windows

# Cài đặt trong file báo lỗi (report.settings_text): chỉ các khoá này; mục tiêu, giới hạn và số của Kế hoạch triệu hồi
# tách ra từng dòng (report_settings)
REPORT_SETTINGS = (['source', 'adb_address'] + [f'targets.{k}' for k in ITEMS] + [f'limits.{k}' for k in LIMIT_FIELDS]
                   + ['auto_restore', 'pin_game', 'tap_delay', 'tap_offset', 'tracker', 'sound', 'hotkey',
                      'window_size', 'theme', 'language'] + [f'planner.{key}' for key, _, _ in planner.FIELDS])
ADB_DEVICE = re.compile(r"(device ')([^'\s]+)(')")      # máy trong lỗi của adb: device 'R5CT...' not found


def size_text(size):
    return f'{size[0]} × {size[1]}'


def needs_resize(cw, ch):
    """Vùng hiển thị game không đúng tỉ lệ 16:9 hoặc hẹp hơn khung chuẩn (ảnh mờ, đọc số kém)."""
    return ch <= 0 or cw < e7bot.MIN_SHARP_W or abs(cw / ch - 16 / 9) > 0.01


def clean_settings(data):
    """Bỏ các giá trị sai kiểu trong settings.json (sửa tay / ghi dở) để mục đó dùng mặc định, thay vì làm tool không mở
    được. Giới hạn phải là số nguyên >= 0, mục tiêu / công tắc là true / false, vị trí / cỡ cửa sổ là [số, số]."""
    if not isinstance(data, dict):
        return {}

    def is_int(v):
        return isinstance(v, int) and not isinstance(v, bool)

    def pair(v):
        return isinstance(v, list) and len(v) == 2 and all(is_int(x) for x in v)
    checks = {'targets': lambda v: isinstance(v, dict), 'limits': lambda v: isinstance(v, dict),
              'window_size': pair, 'app_pos': pair, 'tracker_pos': pair,
              'theme': lambda v: isinstance(v, str), 'language': lambda v: isinstance(v, str),
              'hotkey': lambda v: isinstance(v, str), 'limit_master': lambda v: v is None or isinstance(v, str),
              'source': lambda v: v in ('steam', 'emulator'), 'adb_serial': lambda v: isinstance(v, str),
              'planner': lambda v: isinstance(v, dict)}
    checks.update({k: lambda v: isinstance(v, bool) for k in ('auto_restore', 'pin_game', 'tap_delay', 'tap_offset',
                                                              'sound', 'tracker')})
    out = {k: v for k, v in data.items() if k not in checks or checks[k](v)}
    if 'targets' in out:
        out['targets'] = {k: v for k, v in out['targets'].items() if isinstance(v, bool)}
    if 'limits' in out:
        out['limits'] = {k: v for k, v in out['limits'].items() if is_int(v) and v >= 0}
    return out


def parse_int(text):
    """'' -> 0 (không giới hạn); '1000' / '1,000' / '1.000' / '1 000' -> 1000;
    có đơn vị K / M / B (dấu . hoặc , trước đơn vị là phần thập phân, tối đa 3 chữ số):
    '500k' -> 500000, '1.5M' / '1,5M' -> 1500000, '1.234M' -> 1234000;
    còn lại (chữ, số lẻ không đơn vị như '1.5', nhóm sai như '1,00') -> None (không hợp lệ)."""
    s = text.strip()
    if not s:
        return 0
    if re.fullmatch(r'\d+|\d{1,3}([,. ]\d{3})+', s):
        return int(re.sub(r'[,. ]', '', s))
    m = re.fullmatch(r'(\d+(?:[.,]\d{1,3})?)\s*([kmbKMB])', s)
    if m:
        return int(round(float(m.group(1).replace(',', '.')) * dict(UNITS)[m.group(2).upper()]))
    return None


def compact(n):
    """Số -> dạng rút gọn theo đơn vị lớn nhất nếu viết đúng chính xác (tối đa 3 chữ số thập phân):
    1500000 -> '1.5M', 184000 -> '184K'; không gọn được thì giữ nguyên: 1234567 -> '1,234,567'; 0 -> ''."""
    if not n:
        return ''
    for unit, size in UNITS:
        if n >= size:
            return f'{n / size:.3f}'.rstrip('0').rstrip('.') + unit if (n * 1000) % size == 0 else f'{n:,}'
    return f'{n:,}'


def hotkey_from_event(keysym, state):
    """Phím vừa nhấn (Tk) -> tên phím tắt của hotkey.py ('ctrl+alt+s').
    None: mới nhấn phím bổ trợ (Ctrl / Alt / Shift), chờ phím tiếp theo; '': phím không hỗ trợ."""
    if keysym in MODIFIER_KEYSYMS:
        return None
    if re.fullmatch(r'F([1-9]|1\d|2[0-4])', keysym) or (len(keysym) == 1 and keysym.isascii() and keysym.isalnum()):
        key = keysym.lower()
    elif keysym in TK_KEYS:
        key = TK_KEYS[keysym]
    else:
        return ''
    return '+'.join([name for name, bit in TK_MODIFIERS if state & bit] + [key])


def hotkey_ok(name):
    """Phím tắt dùng được: có Ctrl hoặc Alt (để không bắt nhầm khi gõ chữ), hoặc là F1-F24 / Scroll Lock.
    Pause đứng một mình không nhận."""
    *mods, key = name.split('+')
    return bool({'ctrl', 'alt'} & set(mods)) or bool(re.fullmatch(r'f\d+|scroll lock', key))


def hotkey_text(name):
    return '+'.join(part.title() if len(part) > 1 else part.upper() for part in name.split('+'))


def clock(seconds):
    s = int(seconds)
    return f'{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}' if s >= 3600 else f'{s // 60:02d}:{s % 60:02d}'


def duration(seconds):
    s = int(round(seconds))
    if s >= 3600:
        return t('dur_hm', h=s // 3600, m=s % 3600 // 60)
    if s >= 60:
        return t('dur_ms', m=s // 60, s=s % 60)
    return t('dur_s', s=s)


def relaunch_as_admin():
    """Mở lại tool bằng quyền admin (Windows hỏi UAC). Trả về True nếu đã mở."""
    if getattr(sys, 'frozen', False):
        exe, params = sys.executable, '--run secret-shop/app.py' if os.environ.get('ARKYSUITE_DATA') else None      # trong Arkysuite.exe / .exe riêng
    else:
        exe, params = sys.executable, f'"{os.path.abspath(sys.argv[0])}"'
    try:
        return ctypes.windll.shell32.ShellExecuteW(None, 'runas', exe, params, None, 1) > 32
    except Exception:
        return False


class App:
    def __init__(self, root=None):
        self.root = root or tk.Tk()
        self.hub = root if isinstance(root, EmbeddedRoot) else None      # đang nằm trong cửa sổ chung Arkysuite
        if not self.hub:
            self.root.withdraw()        # chạy riêng: dựng xong mới hiện, cửa sổ hiện một lần đã vẽ đủ (không loé trắng, đổi cỡ)
        self.root.title(TITLE + ' - Steam')
        self.root.resizable(False, False)       # cỡ cố định, chung cho mọi tool (TOOL_SIZE)
        self.q = queue.Queue()
        self.bot = None
        self.scanning = False
        self.adb_wait = None            # nút "Bật ADB giúp tôi": lúc bắt đầu chờ BlueStacks đóng
        self.adb_turned_on = False      # đã bật ADB, chờ người dùng mở lại BlueStacks
        self.closing_since = None
        self.window = self.steam_window = GameWindow()     # Steam: cửa sổ "Epic Seven"; Giả lập: self.emu_window (ADB)
        self.window_found = False
        self.window_size = (0, 0)
        self.last_stats = None
        self.run_limits = Limits()          # giới hạn của lần chạy đang hiển thị (để ước tính thời gian còn lại)
        self.run_state = 'idle'             # idle / scanning / running / stopping / done / failed
        self.tracker = None                 # thanh theo dõi thu nhỏ (Toplevel) khi đang chạy
        self.tracker_pos = None             # vị trí cửa sổ chính lúc ẩn đi để hiện thanh theo dõi
        self.state_before_scan = 'idle'
        self.hotkey_handle = None
        self.capturing_hotkey = False
        self.history_reasons = {}
        self._icons = {}
        self.settings = self.load_settings()
        i18n.set_language((self.hub and self.hub.language) or self.settings.get('language') or i18n.detect())    # trong cửa sổ chung: ngôn ngữ chung
        self.lang_var = tk.StringVar(value=i18n.get_language())
        self.style = ttk.Style(self.root)
        self.skin = Skin(self.root, self.style)     # ảnh bo tròn: nút, công tắc, ô tích, khung
        self.theme_var = tk.StringVar(value=self.settings.get('theme', 'light'))
        if self.hub:
            self.theme_var.set(self.hub.theme)
            self.hub.on_theme = self.set_theme
            self.hub.on_language = self.set_language
        if self.theme_var.get() not in THEMES:
            self.theme_var.set('light')
        self.style.theme_use('clam')
        self.skin.apply(self.palette())     # ảnh vẽ sẵn (biểu tượng ⓘ...) cần có trước khi dựng giao diện
        # Báo lỗi / Góp ý (shared/report.py): hai nút góc trên, nút Báo lỗi… ở tab Lịch sử, lời mời sau một lỗi bất ngờ.
        # make_file chạy ở luồng riêng (không đụng widget / biến Tk); busy: bot đang chạy / đang quét thử
        self.last_error = ''                # lỗi bất ngờ gần nhất trong giao diện (report_error)
        self._error_seen = ''               # ... nguyên văn, để lỗi lặp lại liền (mỗi lần poll) chỉ ghi một lần
        # mọi số serial máy Android thật đã thấy trong lần chạy tool này (remember_devices): lần tìm mới thay máy cũ mà
        # nhật ký vẫn còn serial cũ -> hide_devices vẫn che. frozenset gán lại cả cục: luồng tạo file báo lỗi đọc an toàn
        self._seen_serials = frozenset()
        self.report_making = False          # đang tạo file báo lỗi (tự kiểm tra có thể đang nối ADB): Bắt đầu / Quét thử chờ
        self.report_ctx = {'tool': TITLE, 'key': 'secret-shop', 'version': VERSION, 'data': e7bot.DATA,
                           'details': self.report_details, 'last_error': lambda: self.hide_devices(self.last_error),
                           'log_tail': self.report_log_tail, 'make_file': self.files_for_report, 'pictures': 'game', 'busy_note': True,
                           'busy': self.busy, 'latest': lambda: report.latest_known()}
        self.root.report_callback_exception = self.report_error
        self._texts = []        # (widget, key, tham số, viết hoa) để đổi chữ khi đổi ngôn ngữ
        self._settings_widgets = []     # (widget, trạng thái bình thường): khoá lại khi bot đang chạy
        pos = self.settings.get('app_pos')
        if pos and self.on_screen(*pos):
            self.root.geometry(f'+{pos[0]}+{pos[1]}')

        main = ttk.Frame(self.root, padding=(14, 10, 14, 12))
        main.pack(fill='both', expand=True)

        # Hàng trên cùng (giống mọi tool trong Arkysuite): trạng thái bên trái; 4 nút cố định bên phải: âm báo khi
        # xong, ghim game, thu về thanh theo dõi (khi đang chạy), màu nền; rồi nhóm liên kết GitHub, Báo lỗi, Góp ý, Ủng hộ
        header = ttk.Frame(main)
        header.pack(fill='x', pady=(0, 8))
        self.status_label = ttk.Label(header, text='', style='muted.Pill.TLabel')
        self.status_label.pack(side='left')
        self.sound_var = tk.BooleanVar(value=self.settings.get('sound', True))
        self.pin_var = tk.BooleanVar(value=self.settings.get('pin_game', False))
        self.bar = IconBar(header, self.skin, {'sound': self.toggle_sound, 'pin': self.toggle_pin, 'size': self.show_tracker,
                                               'theme': self.toggle_theme}, dict.fromkeys(IconBar.ORDER, ''),
                           lang=i18n.get_language, report=self.open_report)
        self.bar.frame.pack(side='right')
        self.theme_btn = self.bar.buttons['theme']

        body = ttk.Frame(main)
        body.pack(fill='both', expand=True)
        left = ttk.Frame(body)
        left.grid(row=0, column=0, sticky='nsw')        # cao hết cửa sổ: hàng nút nằm sát đáy
        # đường chia phẳng 1 px (ttk.Separator khắc nổi 2 px), màu tô trong apply_theme
        self.divider = tk.Frame(body, width=1, bd=0, highlightthickness=0)
        self.divider.grid(row=0, column=1, sticky='ns', padx=14)
        right = ttk.Frame(body)
        right.grid(row=0, column=2, sticky='nsew')
        body.columnconfigure(2, weight=1)
        body.rowconfigure(0, weight=1)

        # ---------------- Cột trái: cài đặt
        # Game: chọn Steam / Giả lập (nút chia đoạn: hai lựa chọn luôn hiện đủ) + dòng trạng thái (cỡ cửa sổ, tự mở lại
        # game, địa chỉ ADB nằm trong Nâng cao; ghim là nút góc trên)
        self.emu_window = AdbGame(base=(e7bot.BASE_W, e7bot.BASE_H), serial=self.settings.get('adb_serial') or None)
        self.search_id = 0                      # find_game: lần tìm giả lập mới nhất (kết quả cũ hơn thì bỏ)
        self.searching = False                  # find_game: đang tìm giả lập ở luồng nền (Quét thử / Bắt đầu đang khoá)
        _, sec = self.section(left, 'sec_game')
        track = ttk.Frame(sec, style='SegTrack.TFrame', padding=self.skin.px(2))   # lộ viền bo tròn của rãnh quanh hai đoạn
        track.pack(anchor='w', pady=(0, 6))
        self.source_var = tk.StringVar(value=self.initial_source())
        self.source_btns = []                   # khoá khi bot đang chạy (lock_settings) và khi đang quét thử (scan)
        for value, key in (('steam', 'src_steam'), ('emulator', 'src_emulator')):
            seg = self._tr(ttk.Radiobutton(track, variable=self.source_var, value=value, style='Seg.TRadiobutton',
                                           width=9, command=self.change_source), key)
            seg.pack(side='left')
            self._settings_widgets.append((seg, 'normal'))
            self.source_btns.append(seg)
        row = self.win_row = ttk.Frame(sec, style='CardInner.TFrame')
        row.pack(fill='x')
        find_btn = self._tr(ttk.Button(row, command=self.find_game, style='Card.TButton'), 'btn_find')
        find_btn.pack(side='right', padx=(12, 0))
        self.win_label = ttk.Label(row, text='', style='Card.TLabel')
        self.win_label.pack(side='left', fill='x', expand=True)
        self.win_label.bind('<Configure>', lambda e: self.win_label.config(wraplength=e.width))  # quá dài: xuống dòng
        self._settings_widgets.append((find_btn, 'normal'))     # đang chạy: không đổi cửa sổ bot đang điều khiển
        # Giả lập: chọn máy (chỉ hiện khi có nhiều máy) / "Bật ADB giúp tôi" (BlueStacks tắt ADB) + "Cách bật ADB"
        # (chỉ hiện khi chưa kết nối được)
        self.emu_rows = ttk.Frame(sec, style='CardInner.TFrame')     # chỉ hiện khi có dòng cần hiện (xem show_rows)
        self.device_box = ttk.Combobox(self.emu_rows, state='readonly', style='Card.TCombobox')
        self.device_box.bind('<<ComboboxSelected>>', self.select_device)
        self._settings_widgets.append((self.device_box, 'readonly'))
        self.fix_row = ttk.Frame(self.emu_rows, style='CardInner.TFrame')
        self.enable_btn = self._tr(ttk.Button(self.fix_row, command=self.enable_adb, style='Card.TButton'),
                                   'btn_enable_adb')
        self.help_link = self._tr(ttk.Label(self.fix_row, style='Help.TLabel', cursor='hand2'), 'emu_help')
        self.help_link.bind('<Button-1>', lambda e: webbrowser.open(EMU_HELP.get(self.lang_var.get(), EMU_HELP['en'])))
        self._pinned = set()            # cửa sổ game (hwnd) tool này đã ghim

        # Vật phẩm: mỗi món một dòng gồm ô tích, giá và số lần mua tối đa (ô trống = không giới hạn)
        self.limit_vars, self.limit_entries, self._hints = {}, {}, []
        saved = dict(self.settings.get('limits', {'skystone_budget': 300}))
        if not saved.get('max_refreshes') and saved.get('skystone_budget'):     # settings.json cũ: chỉ đặt Skystone
            saved['max_refreshes'] = saved['skystone_budget'] // e7bot.REFRESH_COST
        head, sec = self.section(left, 'box_items')
        self.info_icon(head, self.show_limits_help)
        self._tr(ttk.Label(head, style='CardMuted.TLabel'), 'max_buys').pack(side='right')
        sec.columnconfigure(0, weight=1)
        self.target_vars = {}
        for row_no, (key, info) in enumerate(ITEMS.items()):
            var = tk.BooleanVar(value=self.settings.get('targets', {}).get(key, True))
            check = ttk.Checkbutton(sec, variable=var, text=info['name'], image=self.icon(key, 18, gap=5, box=21),
                                    compound='left')
            check.grid(row=row_no, column=0, sticky='w')
            self._settings_widgets.append((check, 'normal'))
            self.target_vars[key] = var
            entry = self.limit_entry(sec, BUY_LIMITS[key], saved, enabled=var.get)    # bỏ tích: ô mua tối đa mờ đi
            entry.grid(row=row_no, column=1, padx=(8, 0), pady=1)
            var.trace_add('write', lambda *a, c=check, e=entry, v=var: c.instate(['disabled'])
                          or self.set_entry_state(e, 'normal' if v.get() else 'disabled'))

        # Giới hạn refresh (tổng Skystone tương ứng hiện ngay bên cạnh)
        _, sec = self.section(left, 'sec_refresh')
        self._tr(ttk.Label(sec, style='Card.TLabel'), 'lim_max_refreshes').pack(side='left', padx=(0, 6))
        self.limit_entry(sec, 'max_refreshes', saved).pack(side='left')
        self.sky_equiv = ttk.Label(sec, style='CardMuted.TLabel')
        self.sky_equiv.pack(side='left', padx=(6, 0))
        self.limit_vars['max_refreshes'].trace_add('write', lambda *a: self.show_sky_equiv())

        # Tuỳ chọn: thanh theo dõi nhỏ; phần ít dùng nằm trong "Nâng cao" (mặc định gập)
        _, sec = self.section(left, 'sec_options')
        self.tracker_var = self.add_switch(sec, 'opt_tracker', 'tracker', True, lock=False)
        self.advanced = Expander(sec, self.skin, on_toggle=lambda opened: self.fit_window())
        self._tr(self.advanced.label, 'adv_title')
        adv = self.advanced.body
        src_adv = ttk.Frame(adv, style='CardInner.TFrame')     # phần chỉ dùng cho Steam / chỉ dùng cho giả lập
        src_adv.pack(fill='x')
        self.steam_adv = ttk.Frame(src_adv, style='CardInner.TFrame')
        self.emu_adv = ttk.Frame(src_adv, style='CardInner.TFrame')
        row = ttk.Frame(self.emu_adv, style='CardInner.TFrame')
        row.pack(fill='x', pady=(0, 4))
        self._tr(ttk.Label(row, style='Card.TLabel'), 'adb_address').pack(side='left', padx=(0, 6))
        self.adb_var = tk.StringVar(value=self.settings.get('adb_serial', ''))
        adb_entry = ttk.Entry(row, textvariable=self.adb_var, width=18)
        adb_entry.pack(side='right')                # nhãn trái, ô phải: mép phải thẳng các ô của thẻ
        adb_entry.bind('<Return>', lambda e: self.apply_adb_address())
        adb_entry.bind('<FocusOut>', lambda e: self.apply_adb_address(), add='+')
        self._settings_widgets.append((adb_entry, 'normal'))
        hint = Placeholder(adb_entry, self.adb_var)
        self._tr(hint.hint, 'ph_auto')
        self._hints.append(hint)
        row = ttk.Frame(self.steam_adv, style='CardInner.TFrame')
        row.pack(fill='x')
        self._tr(ttk.Label(row, style='Card.TLabel'), 'size_label').pack(side='left', padx=(0, 6))
        self.size_box = ttk.Combobox(row, state='readonly', width=11, values=[size_text(s) for s in WINDOW_SIZES],
                                     style='Card.TCombobox')
        saved_size = tuple(self.settings.get('window_size', DEFAULT_SIZE))
        self.size_box.current(WINDOW_SIZES.index(saved_size if saved_size in WINDOW_SIZES else DEFAULT_SIZE))
        self.size_box.bind('<<ComboboxSelected>>', lambda e: self.size_box.selection_clear())
        apply_btn = self._tr(ttk.Button(row, command=self.apply_window_size, style='Card.TButton'), 'btn_set_size')
        apply_btn.pack(side='right')
        self.apply_tip = Tip(apply_btn, t('tip_set_size'))
        self.size_box.pack(side='right', padx=(0, 6))
        self._settings_widgets += [(self.size_box, 'readonly'), (apply_btn, 'normal')]
        self.restore_var = self.add_switch(self.steam_adv, 'auto_restore', 'auto_restore', True, pady=4)
        # Giả lập chụp qua cửa sổ (MEmu): thu nhỏ thì không chụp được -> cùng công tắc, chỉ hiện khi máy đang chọn là loại đó
        self.emu_restore = ttk.Frame(self.emu_adv, style='CardInner.TFrame')
        self.add_switch(self.emu_restore, 'auto_restore', 'auto_restore', True, var=self.restore_var)
        self.tap_delay_var = self.add_switch(adv, 'opt_tap_delay', 'tap_delay', False)
        self.tap_offset_var = self.add_switch(adv, 'opt_tap_offset', 'tap_offset', False, info=self.show_tap_help)
        row = ttk.Frame(adv, style='CardInner.TFrame')
        row.pack(fill='x', pady=(6, 0))
        self._tr(ttk.Label(row, style='Card.TLabel'), 'opt_hotkey').pack(side='left', padx=(0, 6))
        hotkey = str(self.settings.get('hotkey', DEFAULT_HOTKEY))
        hotkey = DEFAULT_HOTKEY if hotkey == OLD_DEFAULT_HOTKEY else hotkey
        self.hotkey = hotkey if hotkey_ok(hotkey) else DEFAULT_HOTKEY
        self.hotkey_btn = ttk.Button(row, text=hotkey_text(self.hotkey), width=16, command=self.capture_hotkey,
                                     style='Card.TButton')
        self.hotkey_btn.pack(side='right')
        self.hotkey_btn.bind('<KeyPress>', self.on_hotkey_key)
        self.hotkey_btn.bind('<FocusOut>', lambda e: self.end_hotkey_capture())
        self._settings_widgets.append((self.hotkey_btn, 'normal'))
        row = ttk.Frame(adv, style='CardInner.TFrame')
        if not self.hub:        # trong cửa sổ chung: đổi ngôn ngữ ở menu dưới Arky
            row.pack(fill='x', pady=(6, 0))
        self._tr(ttk.Label(row, style='Card.TLabel'), 'lang_label').pack(side='left', padx=(0, 6))
        self.lang_box = ttk.Combobox(row, state='readonly', width=11, values=list(i18n.LANGUAGES.values()),
                                     style='Card.TCombobox')
        self.lang_box.current(list(i18n.LANGUAGES).index(i18n.get_language()))
        self.lang_box.bind('<<ComboboxSelected>>', lambda e: self.on_language_selected())
        self.lang_box.pack(side='right')

        # Nút: chưa chạy = Quét thử + Bắt đầu (nút chính, rộng gấp đôi); đang chạy = Tạm dừng + Dừng (kèm phím tắt)
        row = ttk.Frame(left)
        row.pack(side='bottom', fill='x', pady=(2, 0))
        row.columnconfigure(0, weight=1, uniform='buttons')
        row.columnconfigure(1, weight=2, uniform='buttons')
        self.scan_btn = self._tr(ttk.Button(row, command=self.scan, style='Big.TButton'), 'btn_scan')
        self.start_btn = self._tr(ttk.Button(row, command=self.start, style='Big.Accent.TButton'), 'btn_start')
        self.pause_btn = ttk.Button(row, command=self.toggle_pause, state='disabled', text=t('btn_pause'),
                                    style='Big.TButton')
        self.stop_btn = ttk.Button(row, command=self.stop, state='disabled', style='Big.Danger.TButton')
        self.show_actions(False)

        # ---------------- Cột phải: theo dõi lần chạy

        cards = ttk.Frame(right)
        cards.pack(fill='x')
        self.card_values = {}
        for i, (name, key) in enumerate(CARDS):
            card = ttk.Frame(cards, style='Card.TFrame', padding=(9, 5, 6, 6))
            card.grid(row=0, column=i, sticky='nsew', padx=(0 if i == 0 else 6, 0))
            cards.columnconfigure(i, weight=1, uniform='card')
            title = ttk.Label(card, style='CardTitle.TLabel')
            if key:
                self._tr(title, key)
            else:
                title.config(text=CARD_NAMES[name])
            title.grid(row=0, column=0, columnspan=2, sticky='w')
            card.columnconfigure(1, weight=1)   # tiêu đề dài hơn icon + số: phần dư dồn về bên phải, số sát icon
            if name in CARD_ICONS:
                ttk.Label(card, image=self.icon(CARD_ICONS[name], 24), style='CardTitle.TLabel').grid(
                    row=1, column=0, sticky='w', padx=(0, 6))
            # ô Skystone: số chiếm cố định 6 ký tự khi tính bố cục và giãn theo chỗ trống của ô (sticky 'ew'), để đổi
            # "414" <-> "414 / 1,000" không làm ô / cửa sổ đổi cỡ (17/11: cỡ đổi -> chọn lại chữ -> cỡ đổi... cửa sổ nháy)
            sky = name == 'sky'
            self.card_values[name] = ttk.Label(card, text='0', style='CardValue.TLabel', width=6 if sky else None)
            self.card_values[name].grid(row=1, column=1 if name in CARD_ICONS else 0, sticky='ew' if sky else 'w')
        self._sky_text = None           # (đầy đủ "414 / 1,000", gọn "414"): ô hẹp thì chỉ hiện số đã tiêu
        self.card_values['sky'].bind('<Configure>', lambda e: self.fit_sky_card())

        self.progress = ttk.Progressbar(right, mode='determinate', maximum=1.0, style='Run.Horizontal.TProgressbar')
        self.progress.pack(fill='x', pady=(10, 0))
        self.progress_label = ttk.Label(right, text='', style='Muted.TLabel')
        self.progress_label.pack(anchor='w', pady=(3, 0))
        # Dòng "Hiện có [vàng] ... [Skystone] ... · đã tiêu [vàng] ..." (ẩn khi chưa chạy)
        self.now_frame = ttk.Frame(right)
        self._tr(ttk.Label(self.now_frame, style='Muted.TLabel'), 'now_title').pack(side='left', padx=(0, 4))
        self.now_gold = ttk.Label(self.now_frame, style='Muted.TLabel', image=self.icon('gold', 16, gap=3),
                                  compound='left')
        self.now_gold.pack(side='left', padx=(0, 8))
        self.now_sky = ttk.Label(self.now_frame, style='Muted.TLabel', image=self.icon('skystone', 16, gap=3),
                                 compound='left')
        self.now_sky.pack(side='left', padx=(0, 4))
        self._tr(ttk.Label(self.now_frame, style='Muted.TLabel'), 'now_spent').pack(side='left', padx=(0, 4))
        self.now_spent = ttk.Label(self.now_frame, style='Muted.TLabel', image=self.icon('gold', 16, gap=3),
                                   compound='left')
        self.now_spent.pack(side='left')

        self.tabs = ttk.Notebook(right)
        self.tabs.pack(fill='both', expand=True, pady=(8, 0))
        tab = ttk.Frame(self.tabs)
        self.tabs.add(tab)
        self.log_box = tk.Text(tab, height=8, width=60, state='disabled', font=(FONT, 9), relief='flat',
                               borderwidth=0, highlightthickness=0, wrap='word', padx=6, pady=4, spacing1=1)
        scroll = ttk.Scrollbar(tab, orient='vertical', command=self.log_box.yview)
        # dòng dài xuống dòng thẳng dưới nội dung, không quay về dưới giờ: thụt đúng bề rộng phần giờ "00:00:00  "
        indent = tkfont.Font(font=self.log_box.cget('font')).measure('00:00:00  ')
        for tag in LOG_COLORS:
            self.log_box.tag_configure(tag, lmargin2=indent)
        self.log_box.config(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.log_box.pack(side='left', fill='both', expand=True)
        tab = ttk.Frame(self.tabs)
        self.tabs.add(tab)
        # Hàng dưới bảng: dòng lý do / "Đã xoá ..." (+ Hoàn tác) bên trái; bên phải Xoá, Xoá tất cả, Mở thư mục dữ liệu.
        # Xoá dòng: Hoàn tác được; Xoá tất cả: hỏi lại trước (confirm)
        bottom = ttk.Frame(tab, padding=(6, 4))
        bottom.pack(side='bottom', fill='x')
        actions = ttk.Frame(bottom)
        actions.pack(side='right')
        im = self.skin.images
        self.hist_delete_btn = self._tr(ttk.Button(actions, command=self.delete_selected_history, compound='left',
                                                   image=(im['btn_trash'], 'disabled', im['btn_trash_dis'])),
                                        'btn_hist_delete')
        self.hist_delete_btn.pack(side='left')
        # Xoá tất cả (hiếm dùng, xoá cả các lần chạy bảng không hiện): không có hình thùng rác nên không trông như cặp nút
        # sinh đôi để bấm nhầm; hỏi lại + Hoàn tác được. Cách Xoá như mọi cặp nút khác (Đại ca 08/12: khoảng rộng trông kì)
        self.hist_delete_all_btn = self._tr(ttk.Button(actions, command=self.delete_all_history), 'btn_hist_delete_all')
        self.hist_delete_all_btn.pack(side='left', padx=(6, 0))
        self.hist_tips = (Tip(self.hist_delete_btn, ''), Tip(self.hist_delete_all_btn, ''))
        self._tr(ttk.Button(actions, command=self.open_data_folder), 'btn_open_data').pack(side='left', padx=(self.skin.px(16), 0))
        self.history_reason = ttk.Label(bottom, text='', style='Muted.TLabel', wraplength=300, justify='left')
        self.history_reason.pack(side='left')
        # Hoàn tác lần xoá vừa rồi: chỉ hiện ngay sau một lần xoá, cạnh dòng "Đã xoá ..." (show_history_reason)
        self.undo_btn = self._tr(ttk.Button(bottom, command=self.undo_history_delete), 'btn_undo')
        # dòng lý do xuống dòng trong phần còn lại bên trái các nút: không bao giờ đẩy nút ra ngoài / nới rộng cửa sổ
        bottom.bind('<Configure>', lambda e: self.history_reason.config(wraplength=max(
            self.skin.px(120), e.width - actions.winfo_reqwidth() - self.undo_btn.winfo_reqwidth() - self.skin.px(24))))
        self.history_totals = ttk.Label(tab, text='', style='Muted.TLabel', justify='left', padding=(6, 4, 6, 4))
        self.history_totals.pack(side='top', fill='x')
        self.history_totals.config(wraplength=self.skin.px(planner.TAB_W - 16))
        tab.bind('<Configure>', lambda e: self.history_totals.config(wraplength=max(self.skin.px(200), e.width - self.skin.px(16))))
        self.totals = None
        self.history_rows = {}          # iid -> dòng lịch sử (9 cột): xoá đúng dòng đó trong file
        self.history_undo = None        # (ảnh chụp trước, sau, số dòng) của lần xoá vừa rồi: nút Hoàn tác
        self.history_note = None        # ('deleted' / 'restored', số dòng): dòng chữ dưới bảng sau khi xoá / hoàn tác
        self.history_popup = None       # menu chuột phải của bảng (history_menu)
        self.history_marked = set()     # các dòng vừa được Hoàn tác (được chọn lại): dòng "Đã khôi phục ..." còn hiện
        self.history = ttk.Treeview(tab, columns=[c for c, _, _ in HISTORY_COLUMNS], show='headings', height=10,
                                    selectmode='extended')      # chọn nhiều dòng bằng Ctrl / Shift để xoá một lần
        for name, _, width in HISTORY_COLUMNS:
            self.history.column(name, width=width, minwidth=width, anchor='w' if name == 'when' else 'e',
                                stretch=name == 'when')
        self.history_scroll = scroll = ttk.Scrollbar(tab, orient='vertical', command=self.history.yview)
        self.history.config(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.history.pack(side='left', fill='both', expand=True)
        # chưa có lần chạy: chữ mờ giữa vùng bảng trống (load_history hiện / ẩn)
        self.history_empty = self._tr(ttk.Label(tab, style='Empty.TLabel'), 'hist_empty')
        self.history.bind('<<TreeviewSelect>>', lambda e: self.on_history_select())
        self.history.bind('<Delete>', lambda e: self.delete_selected_history())
        for key in ('a', 'A'):                  # 'A': khi bật Caps Lock
            self.history.bind(f'<Control-{key}>',
                              lambda e: self.history.selection_set(self.history.get_children()) or 'break')
        for key in ('z', 'Z'):
            self.history.bind(f'<Control-{key}>', lambda e: self.undo_history_delete())
        self.history.bind('<Escape>', lambda e: self.history.selection_set(()))     # bỏ chọn
        self.history.bind('<Button-3>', self.history_menu)
        # Kế hoạch triệu hồi: chỉ tính toán theo bảng tỉ lệ của game, không đụng tới game (planner.py). Planner biết món
        # nào đang được tích mua (bot mua cả Friendship: tốn thêm vàng); tích / bỏ tích một món thì planner tính lại
        self.planner = planner.PlannerTab(self.tabs, self.skin.px, t, self.settings.get('planner', {}),
                                          ticked=lambda: {k: v.get() for k, v in self.target_vars.items()})
        self.tabs.add(self.planner)
        for var in self.target_vars.values():
            var.trace_add('write', lambda *a: self.planner.schedule())

        self.change_language()
        self.apply_theme()
        self.show_source()
        self.find_game(then=lambda: self.pin_var.get() and self.window_found and self.pin_game(True))
        self.setup_hotkey(self.hotkey)
        self.load_history()
        if not self.history_reasons:            # chưa chạy lần nào: nhật ký chỉ cách bắt đầu
            self.log(t('hint_first_run'))
        self._min_size = tuple(self.skin.px(n) for n in TOOL_SIZE)       # cỡ chung; nội dung cần hơn thì to hơn
        self.advanced.toggle()                  # cỡ nhỏ nhất đo lúc mục Nâng cao đang mở: mở / gập sau đó không đổi cỡ
        self.advanced.toggle()
        if not self.hub:
            self.root.deiconify()       # thanh tiêu đề tối đặt lúc còn ẩn (apply_theme) vẫn giữ
        self.root.protocol('WM_DELETE_WINDOW', self.on_close)
        self.root.after(150, self.poll)

    # ------------------------------------------------------------ dựng giao diện
    def icon(self, name, size, gap=0, box=None):
        """Icon tài nguyên (assets/ui) ở cỡ làm sẵn gần nhất với `size` theo độ phóng màn hình, thêm `gap` điểm ảnh trong
        suốt bên phải (khoảng cách tới chữ). `box`: đặt icon giữa một ô rộng cố định (để các dòng chữ đứng sau icon
        thẳng hàng dù icon rộng hẹp khác nhau). Thiếu file thì trả về '' (giao diện vẫn chạy, chỉ không có icon)."""
        key = (name, size, gap, box)
        if key not in self._icons:
            scale = self.root.winfo_fpixels('1i') / 96
            px = min(UI_ICON_SIZES, key=lambda n: abs(n - size * scale))
            try:
                img = tk.PhotoImage(master=self.root, file=os.path.join(e7bot.ASSETS, 'ui', f'{name}_{px}.png'))
                if gap or box:
                    width = max(img.width(), round(box * px / size)) if box else img.width()
                    padded = tk.PhotoImage(master=self.root, width=width + round(gap * scale), height=img.height())
                    padded.tk.call(padded, 'copy', img, '-to', (width - img.width()) // 2, 0)
                    img = padded
            except tk.TclError:
                img = ''
            self._icons[key] = img
        return self._icons[key]

    def add_switch(self, parent, key, setting, default, lock=True, command=None, pady=0, info=None, var=None):
        """Công tắc gạt (chữ `key`, giá trị đã lưu `setting`, mặc định `default`); `lock`: khoá khi bot đang chạy;
        `info`: hàm của biểu tượng ⓘ đặt ngay sau công tắc; `var`: dùng chung biến của một công tắc khác (cùng cài đặt ở
        hai chỗ). Mỗi lần bật / tắt, núm trượt qua Skin.SWITCH_FRAMES khung hình (~70 ms) thay vì nhảy ngay. Trả về biến."""
        var = var or tk.BooleanVar(value=self.settings.get(setting, default))
        if info:
            row = ttk.Frame(parent, style='CardInner.TFrame')
            row.pack(anchor='w', pady=(pady, 0))
            parent, pady = row, 0
        check = self._tr(ttk.Checkbutton(parent, variable=var, style='Switch.TCheckbutton',
                                         **({'command': command} if command else {})), key)
        check.pack(side='left' if info else 'top', anchor='w', pady=(pady, 0))
        if info:
            self.info_icon(parent, info)
        var.trace_add('write', lambda *a: self.slide_switch(check, bool(var.get())))
        if lock:
            self._settings_widgets.append((check, 'normal'))
        return var

    def slide_switch(self, widget, on, step=0):
        frames = Skin.SWITCH_FRAMES
        try:
            if step >= frames:
                widget.config(style='Switch.TCheckbutton')      # khung cuối: ảnh bật / tắt theo trạng thái thật
                return
            widget.config(style=f'A{step + 1 if on else frames - step}.Switch.TCheckbutton')
            widget.after(16, self.slide_switch, widget, on, step + 1)
        except tk.TclError:             # cửa sổ đã đóng giữa chừng
            pass

    def limit_entry(self, parent, key, saved, enabled=None):
        """Ô nhập một giới hạn (chỉ gõ / dán được chữ số + dấu ngăn cách; chữ khác bị chặn); ô trống hiện chữ mờ
        "không giới hạn". `enabled`: hàm trả về False khi ô phải tắt (vật phẩm không tích). Trả về ô nhập."""
        val = saved.get(key, 0)
        var = tk.StringVar(value=f'{val:,}' if val else '')
        entry = ttk.Entry(parent, textvariable=var, width=10, justify='right', validate='key',
                          validatecommand=(parent.register(lambda text: re.fullmatch(r'[\d,. ]*', text) is not None),
                                           '%P'))
        var.trace_add('write', lambda *a: entry.config(style='TEntry'))    # sửa ô bị tô đỏ -> hết đỏ
        self._settings_widgets.append((entry, (lambda: 'normal' if enabled() else 'disabled') if enabled else 'normal'))
        self.limit_vars[key], self.limit_entries[key] = var, entry
        hint = Placeholder(entry, var)
        self._tr(hint.hint, 'ph_no_limit')
        self._hints.append(hint)
        if enabled and not enabled():
            self.set_entry_state(entry, 'disabled')
        return entry

    def set_entry_state(self, entry, state):
        """Bật / tắt một ô giới hạn; chữ mờ "không giới hạn" đổi màu theo."""
        entry.config(state=state)
        for hint in self._hints:
            if hint.entry is entry:
                hint.refresh()

    def show_sky_equiv(self):
        """Cạnh ô Refresh tối đa: tổng Skystone tương ứng (mỗi refresh 3 Skystone)."""
        n = parse_int(self.limit_vars['max_refreshes'].get())
        self.sky_equiv.config(text=t('sky_equiv', n=n * e7bot.REFRESH_COST) if n else '')

    def show_actions(self, running):
        """Hàng nút dưới cột trái: chưa chạy = Quét thử + Bắt đầu; đang chạy = Tạm dừng + Dừng (kèm phím tắt dừng)."""
        for btn in (self.scan_btn, self.start_btn, self.pause_btn, self.stop_btn):
            btn.grid_forget()
        side, main = (self.pause_btn, self.stop_btn) if running else (self.scan_btn, self.start_btn)
        side.grid(row=0, column=0, sticky='ew')
        main.grid(row=0, column=1, sticky='ew', padx=(6, 0))
        self.stop_btn.config(text=self.stop_text())

    def render_bar(self):
        """4 nút góc trên bên phải: biểu tượng theo trạng thái hiện tại, chữ chú thích theo ngôn ngữ, nói việc nút sẽ
        làm khi bấm lúc này."""
        bar, sound, pin, theme = self.bar, self.sound_var.get(), self.pin_var.get(), self.theme_var.get()
        bar.show('sound', 'bell' if sound else 'bell_off', on=sound,
                 tip=t('tip_sound_turn_off' if sound else 'tip_sound_turn_on'))
        bar.show('pin', 'pin' if pin else 'pin_off', on=pin, tip=t('tip_unpin' if pin else 'tip_pin'))
        bar.show('size', 'shrink', enabled=bool(self.bot), tip=t('tip_tracker'))
        bar.show('theme', THEME_ICON[theme], tip=t('tip_to_light' if theme == 'dark' else 'tip_to_dark'))

    def toggle_sound(self):
        self.sound_var.set(not self.sound_var.get())
        self.render_bar()
        if self.sound_var.get():
            play_sound(True)            # vừa bật: nghe thử

    def toggle_pin(self):
        self.pin_var.set(not self.pin_var.get())
        self.render_bar()
        self.apply_pin()

    def fit_window(self):
        """Cỡ nhỏ nhất của cửa sổ = cỡ lớn nhất nội dung từng cần (mục Nâng cao mở): chỉ tăng, không co lại,
        nên mở / gập mục Nâng cao hay đổi dòng trạng thái không làm cửa sổ nhảy cỡ."""
        self.root.update_idletasks()
        need = self.root.winfo_reqwidth(), self.root.winfo_reqheight()
        self._min_size = tuple(max(a, b) for a, b in zip(self._min_size, need))
        self.root.minsize(*self._min_size)

    def info_icon(self, head, command):
        """Biểu tượng ⓘ nhỏ cạnh tiêu đề mục (thay nút ? / i): xám nhạt, rê chuột thì màu nhấn + con trỏ bàn tay, bấm
        để xem giải thích."""
        icon = ttk.Label(head, image=self.skin.images['info'], style='Card.TLabel', cursor='hand2')
        icon.pack(side='left', padx=(5, 0))
        icon.bind('<Enter>', lambda e: icon.config(image=self.skin.images['info_hover']))
        icon.bind('<Leave>', lambda e: icon.config(image=self.skin.images['info']))
        icon.bind('<Button-1>', lambda e: command())
        return icon

    def section(self, parent, key):
        """Một mục ở cột trái: khung bo góc (như các ô số liệu bên phải) gồm tiêu đề chữ hoa nhỏ màu xám + nội dung.
        Trả về (hàng tiêu đề, khung nội dung); widget đặt trong khung dùng style 'Card.*' / 'Switch.*' (nền khung)."""
        frame = ttk.Frame(parent, style='Card.TFrame', padding=(12, 8, 12, 10))
        frame.pack(fill='x', pady=(0, 8))
        head = ttk.Frame(frame, style='CardInner.TFrame')
        head.pack(fill='x')
        self._tr(ttk.Label(head, style='Section.TLabel'), key, upper=True).pack(side='left')
        content = ttk.Frame(frame, style='CardInner.TFrame')
        content.pack(fill='x', pady=(4, 0))
        return head, content

    # ------------------------------------------------------------ ngôn ngữ
    def _tr(self, widget, key, upper=False, **kw):
        """Đặt chữ cho widget theo ngôn ngữ hiện tại và ghi nhớ để đổi khi đổi ngôn ngữ."""
        self._texts.append((widget, key, kw, upper))
        text = t(key, **kw)
        widget.config(text=text.upper() if upper else text)
        return widget

    def change_language(self):
        i18n.set_language(self.lang_var.get())
        if self.hub:
            self.hub.report(language=self.lang_var.get())
        for widget, key, kw, upper in self._texts:
            text = t(key, **kw)
            widget.config(text=text.upper() if upper else text)
        self.apply_tip.text = t('tip_set_size')
        self.tabs.tab(0, text=t('tab_log'))
        self.tabs.tab(1, text=t('tab_history'))
        self.tabs.tab(2, text=planner.pt('tab_planner'))
        self.planner.retranslate()
        for name, key, _ in HISTORY_COLUMNS:
            self.history.heading(name, text=t(key) if key in i18n.STRINGS else key,
                                 anchor='w' if name == 'when' else 'e')    # tiêu đề căn như số trong cột
        if self.capturing_hotkey:
            self.hotkey_btn.config(text=t('hotkey_press'))
        if self.tracker:
            self.tr_stop.config(text=t('btn_stop'))
        self.stop_btn.config(text=self.stop_text())
        self.show_title()
        self.show_sky_equiv()
        self.render_bar()
        self.update_pause_btn()
        self.render_totals()
        self.show_window_status()
        self.render_stats(self.last_stats)
        self.show_history_reason()

    def on_language_selected(self):
        self.lang_box.selection_clear()
        self.lang_var.set(list(i18n.LANGUAGES)[self.lang_box.current()])
        self.change_language()

    def set_language(self, code):
        """Từ cửa sổ chung: người dùng vừa đổi ngôn ngữ ở tool khác."""
        if code in i18n.LANGUAGES and code != self.lang_var.get():
            self.lang_var.set(code)
            self.lang_box.current(list(i18n.LANGUAGES).index(code))
            self.change_language()

    # ------------------------------------------------------------ màu nền
    def set_theme(self, theme):
        if theme != self.theme_var.get():
            self.toggle_theme()

    def toggle_theme(self):
        self.theme_var.set('dark' if self.theme_var.get() == 'light' else 'light')
        self.apply_theme()

    def palette(self):
        return PALETTES[self.theme_var.get()]

    def apply_theme(self):
        """Tô màu toàn bộ giao diện theo màu nền Sáng / Tối."""
        c = self.palette()
        s = self.style
        s.theme_use('clam')
        self.skin.apply(c)
        base = (FONT, 9)
        s.configure('.', background=c['bg'], foreground=c['fg'], fieldbackground=c['panel'], bordercolor=c['border'],
                    lightcolor=c['bg'], darkcolor=c['bg'], troughcolor=c['hover'], insertcolor=c['fg'],
                    selectbackground=c['accent'], selectforeground=c['accent_fg'], focuscolor=c['bg'], font=base)
        s.map('.', foreground=[('disabled', c['disabled'])])
        # 'clam' tự đổi `background` khi khoá / rê chuột / bấm (xám rất sáng). Với ảnh bo tròn, `background` là màu ở
        # 4 góc trong suốt -> hiện vệt trắng ở góc (17/11: nút Pause / Stop khi khoá). Bỏ hết, màu góc luôn = màu nền.
        for style in ('.', 'TButton', 'TEntry', 'TCombobox', 'TNotebook.Tab'):
            s.map(style, background=[])
        s.configure('TLabel', background=c['bg'], foreground=c['fg'])
        s.configure('Muted.TLabel', foreground=c['muted'])
        # khung bo góc: ảnh vẽ sẵn (ui_style); `background` = màu hiện ở 4 góc ngoài khung = nền cửa sổ
        s.configure('Card.TFrame', background=c['bg'])
        s.configure('CardInner.TFrame', background=c['card'])
        s.configure('Card.TLabel', background=c['card'], foreground=c['fg'])
        s.configure('CardMuted.TLabel', background=c['card'], foreground=c['muted'])
        s.configure('Help.TLabel', background=c['card'], foreground=c['accent'], font=(FONT, 9, 'underline'))
        s.configure('Section.TLabel', background=c['card'], foreground=mix(c['fg'], c['muted'], 0.35),
                    font=(FONT + ' Semibold', 9))
        for key in Skin.PILLS:          # nhãn trạng thái dạng viên thuốc (render_status chọn màu)
            s.configure(f'{key}.Pill.TLabel', background=c['bg'], foreground=c[key], padding=0,
                        font=(FONT + ' Semibold', 9))
        s.configure('CardTitle.TLabel', background=c['card'], foreground=c['muted'], font=(FONT, 8))
        s.configure('CardValue.TLabel', background=c['card'], foreground=c['fg'], font=(FONT + ' Semibold', 14))
        # nút bo tròn (ảnh vẽ sẵn, đổi màu khi rê chuột / bấm); `background` = màu ở 4 góc = nền nơi đặt nút
        s.configure('TButton', background=c['bg'], foreground=c['fg'], padding=(8, 2), width=0)    # nút vừa chữ
        s.map('TButton', foreground=[('disabled', c['disabled'])])
        s.configure('Card.TButton', background=c['card'])
        for kind, color in (('Accent', 'gold_fg'), ('Danger', 'accent_fg')):     # Start / Dừng
            s.configure(f'{kind}.TButton', foreground=c[color], padding=(16, 2), font=(FONT + ' Semibold', 9))
            s.map(f'{kind}.TButton', foreground=[('disabled', c['disabled'])])
            s.configure(f'Big.{kind}.TButton', padding=(6, 5), font=(FONT + ' Semibold', 10))
        s.configure('Big.TButton', padding=(6, 5), font=(FONT, 10))     # hàng nút dưới cột trái: cao hơn nút thường
        s.configure('Icon.TButton', padding=(5, 4))       # nút ảnh biểu tượng: 4 nút góc trên, nút của thanh theo dõi
        # ô nhập bo góc (ảnh vẽ sẵn; Bad.TEntry = viền đỏ khi nhập sai); mọi ô nhập đều nằm trong khung bo góc
        s.configure('TEntry', background=c['card'], foreground=c['fg'], insertcolor=c['fg'], padding=(4, 1))
        s.map('TEntry', foreground=[('disabled', c['disabled'])])     # ô khoá mờ như ô tích khoá và chữ "không giới hạn"
        # ô tích (vật phẩm) và công tắc (tuỳ chọn): ảnh vẽ sẵn; mọi ô tích / công tắc đều nằm trong khung bo góc
        s.configure('TCheckbutton', background=c['card'], foreground=c['fg'], focuscolor=c['card'], padding=(0, 2))
        s.map('TCheckbutton', background=[('active', c['card'])], foreground=[('disabled', c['disabled'])])
        # ô chọn bo góc: `background` = màu 4 góc (ô ngôn ngữ trên nền cửa sổ, ô cỡ cửa sổ game trong khung)
        s.configure('TCombobox', background=c['bg'], foreground=c['fg'], padding=(6, 1))
        s.map('TCombobox', foreground=[('readonly', c['fg'])], selectbackground=[('readonly', c['panel'])],
              selectforeground=[('readonly', c['fg'])])
        s.configure('Card.TCombobox', background=c['card'])
        s.configure('TSeparator', background=c['border'])
        s.configure('Run.Horizontal.TProgressbar', background=c['bg'], troughcolor=c['hover'],
                    bordercolor=c['hover'], lightcolor=c['gold'], darkcolor=c['gold'], thickness=6)
        s.configure('TNotebook', background=c['bg'], bordercolor=mix(c['card'], c['border'], 0.55), tabmargins=(0, 0, 0, 0))
        # tab gạch chân (ảnh vẽ sẵn): tab đang chọn chữ đậm màu + gạch màu nhấn
        s.configure('TNotebook.Tab', background=c['bg'], foreground=c['muted'], padding=(12, 3, 12, 5))
        # 'clam' đổi padding của tab đang chọn (6 4 6 2): chữ nhảy 3-6 px khi chuyển tab -> giữ đúng padding như tab thường
        s.map('TNotebook.Tab', foreground=[('selected', c['fg']), ('active', c['fg'])],
              padding=[('selected', (12, 3, 12, 5))])
        s.configure('Treeview', background=c['panel'], fieldbackground=c['panel'], foreground=c['fg'],
                    bordercolor=c['panel'], lightcolor=c['panel'], darkcolor=c['panel'], rowheight=20)
        s.map('Treeview', background=[('selected', c['accent'])], foreground=[('selected', c['accent_fg'])])
        s.configure('Treeview.Heading', background=c['bg'], foreground=c['muted'], bordercolor=c['border'],
                    lightcolor=c['bg'], darkcolor=c['bg'], relief='flat', font=(FONT, 8))
        s.map('Treeview.Heading', background=[('active', c['hover'])])
        # thanh cuộn mảnh (ảnh con trượt vẽ sẵn, không mũi tên)
        s.configure('TScrollbar', background=c['panel'], troughcolor=c['panel'], bordercolor=c['panel'],
                    lightcolor=c['panel'], darkcolor=c['panel'])
        s.configure('Empty.TLabel', background=c['panel'], foreground=c['muted'])     # "Chưa có lần chạy nào." giữa bảng
        self.root.configure(bg=c['bg'])
        self.divider.config(bg=mix(c['bg'], c['border'], 0.5))
        self.log_box.config(bg=c['panel'], fg=c['fg'], insertbackground=c['fg'],
                            selectbackground=c['accent'], selectforeground=c['accent_fg'])
        for tag, key in LOG_COLORS.items():
            self.log_box.tag_configure(tag, foreground=c[key])
        # danh sách thả xuống của các ô chọn (Listbox riêng của Tk, không theo ttk.Style)
        for box in (self.size_box, self.lang_box):
            listbox = f'{box.tk.call("ttk::combobox::PopdownWindow", box)}.f.l'
            box.tk.call(listbox, 'configure', '-background', c['panel'], '-foreground', c['fg'],
                        '-selectbackground', c['accent'], '-selectforeground', c['accent_fg'])
        self.render_bar()
        self.show_window_status()
        self.render_status()
        dark = self.theme_var.get() == 'dark'
        dark_title_bar(self.root, dark)
        if self.tracker:
            self.tracker.configure(bg=c['bg'])
            dark_title_bar(self.tracker, dark)
        if self.hub:
            self.hub.report(theme=self.theme_var.get())

    # ------------------------------------------------------------ kích thước cửa sổ game
    def apply_window_size(self):
        """Đổi cửa sổ game theo kích thước đang chọn. Trả về True nếu thành công."""
        if self.bot:
            return False
        if not self.window.alive() and not self.find_window():
            messagebox.showerror(t('title_error'), t('err_no_window'))
            return False
        w, h = WINDOW_SIZES[self.size_box.current()]
        error = self.window.set_client_size(w, h)
        self.find_window()
        if error:
            cw, ch = self.window_size
            messagebox.showerror(t('title_error'), t(error, w=w, h=h, cw=cw, ch=ch))
            return False
        self.log(t('size_applied', w=w, h=h))
        return True

    def ensure_game_size(self):
        """Trước khi chạy / quét thử: cửa sổ game không đúng tỉ lệ 16:9 hoặc hẹp hơn khung chuẩn thì tự đổi về kích thước
        đang chọn (màn hình nhỏ: cỡ 16:9 lớn nhất vừa màn hình). Không đổi được mà ảnh vẫn đủ lớn để đọc thì chạy tiếp
        kèm cảnh báo. Trả về False nếu không chạy được. Giả lập: không đổi cài đặt của giả lập (ready_window đã kiểm
        tra tỉ lệ 16:9)."""
        import win32gui
        if self.emulator_mode():
            return True
        if self.window.minimized():
            if not self.restore_var.get():
                return True                 # đã tắt "tự mở lại": bot chờ người dùng mở lại như trước
            self.window.restore_no_focus()
            self.log(t('log_restored'), 'warn')
        _, _, cw, ch = win32gui.GetClientRect(self.window.hwnd)
        if not needs_resize(cw, ch):
            return True
        w, h = WINDOW_SIZES[self.size_box.current()]
        error = self.window.set_client_size(w, h, shrink=True)
        self.find_window()
        if not error:
            self.log(t('size_auto', cw=cw, ch=ch, w=self.window_size[0], h=self.window_size[1]))
            return True
        reason = t(error, w=w, h=h, cw=self.window_size[0], ch=self.window_size[1])
        width = self.window.content_width()
        if width >= e7bot.MIN_CONTENT_W:
            self.log(t('warn_prefix', msg=t('size_auto_fail', reason=reason)), 'warn')
            return True
        messagebox.showerror(t('title_error'), reason)
        return False

    # ------------------------------------------------------------ settings
    def load_settings(self):
        try:
            with open(SETTINGS, encoding='utf-8') as f:
                return clean_settings(json.load(f))
        except Exception:
            return {}

    def save_settings(self):
        # Đang hiện thanh theo dõi thì cửa sổ chính bị ẩn: lấy vị trí đã ghi lúc ẩn
        pos = self.tracker_pos if self.tracker else [self.root.winfo_x(), self.root.winfo_y()]
        data = {
            'targets': {k: v.get() for k, v in self.target_vars.items()},
            'limits': {k: parse_int(v.get()) or 0 for k, v in self.limit_vars.items()},
            'auto_restore': self.restore_var.get(),
            'source': self.source_var.get(),
            'adb_serial': self.adb_var.get().strip(),
            'theme': self.theme_var.get(),
            'language': self.lang_var.get(),
            'window_size': list(WINDOW_SIZES[self.size_box.current()]),
            'app_pos': pos,
            'pin_game': self.pin_var.get(),
            'tap_delay': self.tap_delay_var.get(),
            'tap_offset': self.tap_offset_var.get(),
            'sound': self.sound_var.get(),
            'tracker': self.tracker_var.get(),
            'hotkey': self.hotkey,
            'tracker_pos': self.tracker_position(),
            'planner': self.planner.values(),
        }
        try:       # ghi ra file tạm rồi thay hẳn: tắt máy / đầy ổ giữa chừng không làm hỏng settings.json đang có
            os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
            tmp = SETTINGS + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2)
            os.replace(tmp, SETTINGS)
        except Exception:
            pass

    # ------------------------------------------------------------ phím tắt dừng
    def setup_hotkey(self, name):
        """Đăng ký phím tắt dừng toàn hệ thống (bỏ phím cũ chỉ khi phím mới đăng ký được). True nếu được."""
        try:
            handle = Hotkey(name, lambda: self.q.put(('hotkey', None)))
            if self.hotkey_handle is not None:
                self.hotkey_handle.remove()
            self.hotkey_handle = handle
            return True
        except Exception as e:
            self.log(t('log_hotkey_fail', e=t('hotkey_taken') if isinstance(e, HotkeyTaken) else e), 'warn')
            return False

    def stop_text(self):
        """Chữ nút Dừng: chỉ ghi phím tắt khi phím đã đăng ký được (chương trình khác giữ phím thì chỉ ghi Dừng)."""
        return t('btn_stop_key', hotkey=hotkey_text(self.hotkey)) if self.hotkey_handle else t('btn_stop')

    def capture_hotkey(self):
        """Bấm vào ô phím tắt: chờ người dùng nhấn tổ hợp phím mới (Esc để huỷ)."""
        if self.capturing_hotkey:
            return
        self.capturing_hotkey = True
        self.hotkey_btn.config(text=t('hotkey_press'))
        self.hotkey_btn.focus_set()

    def end_hotkey_capture(self):
        self.capturing_hotkey = False
        self.hotkey_btn.config(text=hotkey_text(self.hotkey))

    def on_hotkey_key(self, event):
        if not self.capturing_hotkey:
            return None
        if event.keysym == 'Escape':
            self.end_hotkey_capture()
            return 'break'
        name = hotkey_from_event(event.keysym, event.state)
        if name is None:                    # mới nhấn Ctrl / Alt / Shift: chờ phím tiếp theo
            return 'break'
        if not name:
            self.log(t('hotkey_unsupported'), 'warn')
        elif not hotkey_ok(name):
            self.log(t('hotkey_bad', hotkey=hotkey_text(name)), 'warn')
        elif name != self.hotkey and self.setup_hotkey(name):
            self.hotkey = name
            self.stop_btn.config(text=self.stop_text())
            self.log(t('hotkey_set', hotkey=hotkey_text(name)))
        self.end_hotkey_capture()
        return 'break'

    # ------------------------------------------------------------ hành động
    def find_window(self):
        if self.bot:        # bot đang điều khiển cửa sổ này: không tìm lại (có thể chọn nhầm cửa sổ khác / mất cửa sổ)
            return self.window_found
        self.window_found = self.window.find()
        if self.window_found and self.emulator_mode():
            self.window.read_size()             # lấy độ phân giải màn hình máy
            self.window_size = self.window.size
        elif self.window_found:
            import win32gui
            _, _, w, h = win32gui.GetClientRect(self.window.hwnd)
            self.window_size = (w, h)
        self.show_window_status()
        return self.window_found

    def find_game(self, then=None):
        """Tìm game khi người dùng mở tool / bấm Tìm lại / đổi nguồn. Steam: tìm ngay (vài ms). Giả lập: tìm ở luồng nền vì
        adb chậm (~0,2 giây, lần đầu sau khi bật máy ~5 giây khi bộ ADB tự khởi động): ô Game báo đang tìm, Quét thử / Bắt
        đầu khoá tới khi có kết quả, giao diện không đứng. Xong thì gọi then()."""
        if self.scanning:                       # quét thử đang dùng máy hiện tại: không thay / đóng nó giữa chừng
            return
        self.search_id += 1
        if not self.emulator_mode() or self.bot:
            if self.searching and not self.bot:     # về Steam khi lần tìm giả lập chưa xong: mở lại 2 nút lần tìm đó đã khoá
                self.scan_btn.config(state='normal')
                self.start_btn.config(state='normal')
            self.searching = False
            self.find_window()
            then and then()
            return
        sid, old, box = self.search_id, self.emu_window, []
        game = AdbGame(base=old.base, serial=old.wanted, adb=old.adb)

        def work():
            try:
                found = game.find()
                if found:
                    game.read_size()
            except Exception:                   # lỗi lạ khi dò: coi như không thấy, ô Game báo như thường
                found = False
            box.append(found)

        def done():
            if not box:
                self.root.after(30, done)
                return
            if sid != self.search_id or not self.emulator_mode() or self.bot:
                game.close()                    # đã có lần tìm mới hơn / đã về Steam: bỏ kết quả này
                return
            repin = self.pin_var.get() and old.hwnd in self._pinned and old.hwnd != game.hwnd
            if repin:
                self.pin_game(False)            # tìm lại ra máy / cửa sổ khác: bỏ ghim cửa sổ cũ, ghim cửa sổ mới
            self.emu_window, self.window = game, game
            self.remember_devices()
            if repin and box[0]:
                self.pin_game(True)
            old.close()
            self.window_found, self.window_size = box[0], game.size
            self.searching = False
            self.scan_btn.config(state='normal')
            self.start_btn.config(state='normal')
            self.show_window_status()
            then and then()

        threading.Thread(target=work, daemon=True).start()
        self.window_found, self.searching = False, True
        self.win_label.config(text='● ' + t('emu_searching'), foreground=self.palette()['muted'])
        self.show_rows(None)
        self.scan_btn.config(state='disabled')
        self.start_btn.config(state='disabled')
        self.root.after(30, done)

    # ------------------------------------------------------------ Steam / Giả lập
    def emulator_mode(self):
        return self.source_var.get() == 'emulator'

    def initial_source(self):
        """Lựa chọn đã lưu; lần đầu: thấy cửa sổ Steam thì Steam, không thấy mà có giả lập đang chạy thì Giả lập."""
        saved = self.settings.get('source')
        if saved:
            return saved
        if self.steam_window.find():
            return 'steam'
        try:
            return 'emulator' if detect_emulators() else 'steam'
        except Exception:
            return 'steam'

    def show_source(self):
        """Bot điều khiển nguồn đang chọn; mục Nâng cao chỉ hiện những tuỳ chọn dùng được với nguồn đó."""
        emu = self.emulator_mode()
        self.window = self.emu_window if emu else self.steam_window
        if not emu:
            self.emu_window.close()             # rời giả lập: đóng phiên adb shell mở sẵn
        self.window_found = False
        (self.steam_adv if emu else self.emu_adv).pack_forget()
        (self.emu_adv if emu else self.steam_adv).pack(fill='x')
        self.show_title()

    def show_title(self):
        """Tên cửa sổ (khi chạy riêng) theo nguồn đang chọn: Secret Shop - Steam / - Emulator."""
        self.root.title(TITLE + ' - ' + t('src_emulator' if self.emulator_mode() else 'src_steam'))

    def change_source(self):
        if self.bot or self.scanning:
            # nút đã đổi biến trước khi gọi hàm này: trả nút về nguồn bot / lần quét đang dùng (như ô chọn máy)
            self.source_var.set('emulator' if self.window is self.emu_window else 'steam')
            return
        if self.pin_var.get() and self.window_found:
            self.pin_game(False)                # bỏ ghim cửa sổ cũ (trả về như trước)
        self.show_source()
        self.find_game(then=self.after_source)
        self.fit_window()

    def after_source(self):
        if self.pin_var.get() and self.window_found:
            self.pin_game(True)
        self.fit_window()

    def select_device(self, _event=None):
        """Nhiều máy giả lập: chọn máy bot sẽ điều khiển. Đang quét thử / đang chạy thì không đổi (luồng đó đang dùng máy
        cũ): ô chọn quay về máy cũ."""
        self.device_box.selection_clear()
        w = self.emu_window
        if self.bot or self.scanning:
            self.device_box.current(next((i for i, (_, s) in enumerate(w.devices) if s == w.serial), 0))
            return
        i = self.device_box.current()
        pinned = self.pin_var.get() and self.window_found
        if pinned:
            self.pin_game(False)                # bỏ ghim cửa sổ của máy cũ (trả về như trước khi ghim)
        if 0 <= i < len(self.emu_window.devices) and self.emu_window.select(self.emu_window.devices[i][1]):
            self.remember_devices()
            self.emu_window.read_size()
            self.window_size = self.emu_window.size
            self.show_window_status()
        if pinned:
            self.pin_game(True)                 # ghim cửa sổ của máy vừa chọn

    def apply_adb_address(self):
        """Địa chỉ ADB tự nhập (vd. 127.0.0.1:5555 cho BlueStacks Hyper-V); để trống = tự dò."""
        value = self.adb_var.get().strip() or None
        if value != self.emu_window.wanted:
            self.remember_devices()             # địa chỉ cũ có thể đã nằm trong nhật ký
            self.emu_window.wanted = value
            if self.emulator_mode() and not self.bot:
                self.find_game()

    def show_emulator_status(self):
        if self.searching:                      # đổi nền / ngôn ngữ khi đang tìm (find_game): vẫn báo đang tìm
            self.win_label.config(text='● ' + t('emu_searching'), foreground=self.palette()['muted'])
            self.show_rows(None)
            return
        w, c = self.emu_window, self.palette()
        if self.window_found:
            text = (t('emu_found', name=w.emulator, w=w.size[0], h=w.size[1]) if w.size[0]
                    else t('emu_found_nosize', name=w.emulator))
        else:
            text = t({'adb_no_emulator': 'emu_none', 'adb_off_bluestacks': 'emu_adb_off',
                      'adb_refused': 'emu_adb_refused'}.get(w.problem, 'emu_no_device'))
        if self.window_found or w.problem == 'adb_off_bluestacks':
            self.adb_turned_on = False          # đã kết nối, hoặc BlueStacks mở lại mà ADB vẫn tắt: báo như thường
        if not self.window_found and (self.adb_wait or self.adb_turned_on):
            wait = bool(self.adb_wait)
            self.win_label.config(text='● ' + t('emu_wait_close' if wait else 'emu_adb_on'),
                                  foreground=c['warn' if wait else 'ok'])
            self.show_rows(None)
            return
        self.win_label.config(text='● ' + text, foreground=c['ok'] if self.window_found else c['bad'])
        by_window = self.window_found and w.emulator in WINDOW_CAPTURE
        if by_window != bool(self.emu_restore.winfo_manager()):
            if by_window:
                self.emu_restore.pack(fill='x')
            else:
                self.emu_restore.pack_forget()
            self.fit_window()
        if self.window_found and len(w.devices) > 1:
            self.device_box.config(values=[f'{name} · {serial}' for name, serial in w.devices],
                                   width=max(len(f'{n} · {s}') for n, s in w.devices))
            self.device_box.current(next(i for i, (_, s) in enumerate(w.devices) if s == w.serial))
            self.show_rows(self.device_box)
        elif self.window_found:
            self.show_rows(None)
        else:
            self.enable_btn.pack_forget()
            self.help_link.pack_forget()
            if w.problem == 'adb_off_bluestacks':
                self.enable_btn.pack(side='left', padx=(0, 10))
            self.help_link.pack(side='left')
            self.show_rows(self.fix_row)

    def show_rows(self, widget):
        """Dòng phụ dưới trạng thái giả lập (ô chọn máy / "Cách bật ADB") hoặc không dòng nào. Không có dòng nào thì gỡ
        luôn khung chứa: khung Tk không tự co lại khi hết nội dung, sẽ để lại khoảng trống."""
        for w in (self.device_box, self.fix_row):
            if w is not widget:
                w.pack_forget()
        if widget is None:
            self.emu_rows.pack_forget()
            return
        widget.pack(anchor='w', pady=(6, 0))
        self.emu_rows.pack(fill='x', after=self.win_row)

    def enable_adb(self):
        """Nút "Bật ADB giúp tôi" (BlueStacks tắt ADB). BlueStacks chỉ đọc cài đặt lúc mở (sửa file khi đang chạy không có
        tác dụng), nên đợi người dùng đóng BlueStacks rồi mới bật công tắc ADB trong bluestacks.conf."""
        if self.adb_wait or not messagebox.askokcancel(t('title_enable_adb'), t('msg_enable_adb')):
            return
        self.adb_wait = time.time()
        self.wait_bluestacks()

    def wait_bluestacks(self):
        if not self.adb_wait:
            return
        if not self.emulator_mode():            # chuyển sang Steam: thôi chờ
            self.adb_wait = None
            return
        try:
            running = any(e['name'] == 'BlueStacks' for e in detect_emulators())
        except Exception:
            running = True                      # không biết chắc BlueStacks đã đóng: chưa ghi
        if running:
            if time.time() - self.adb_wait > 600:
                self.adb_wait = None
                self.log(t('log_adb_wait_over'), 'warn')
            else:
                self.root.after(1000, self.wait_bluestacks)
            self.show_window_status()
            return
        self.adb_wait = None
        try:
            enable_bluestacks_adb()
        except OSError as e:
            self.show_window_status()
            messagebox.showerror(t('title_error'), t('err_enable_adb', e=e))
            return
        self.adb_turned_on = True
        self.log(t('log_adb_enabled', path=BLUESTACKS_CONF + '.arkysuite.bak'), 'done')
        self.find_window()

    def show_window_status(self):
        if self.emulator_mode():
            self.show_emulator_status()
            return
        self.show_rows(None)
        if self.window_found and self.window.count > 1:
            text = t('win_found_many', n=self.window.count)
        elif self.window_found and self.window.minimized():
            text = t('win_found_min')
        elif self.window_found:
            text = t('win_found', w=self.window_size[0], h=self.window_size[1])
        else:
            text = t('win_not_found')
        c = self.palette()
        ok = self.window_found and self.window.count <= 1
        self.win_label.config(text='● ' + text, foreground=c['ok'] if ok else c['bad'])

    def ready_window(self):
        """Tìm lại cửa sổ game ngay trước khi chạy / quét thử. Không thấy, hoặc đang mở hơn một cửa sổ Epic Seven
        (không biết điều khiển cái nào), hoặc tool khác trong cửa sổ chung đang chạy, thì báo và trả về False."""
        if self.hub and self.hub.blocked:
            messagebox.showerror(t('title_error'), t('err_other_tool', name=self.hub.blocked))
            return False
        if not self.find_window():
            key = 'err_no_window'
            if self.emulator_mode():
                key = 'err_emu_adb_off' if self.window.problem == 'adb_off_bluestacks' else 'err_emu_none'
            messagebox.showerror(t('title_error'), t(key))
            return False
        if self.emulator_mode():
            w, h = self.window.size
            if not self.window.game_open():
                messagebox.showerror(t('title_error'), t('err_emu_no_game', name=self.window.emulator))
                return False
            if not w or abs(w / h - 16 / 9) > 0.02:
                messagebox.showerror(t('title_error'), t('err_emu_ratio', w=w, h=h))
                return False
            return True
        if self.window.count > 1:
            messagebox.showerror(t('title_error'), t('err_many_windows', n=self.window.count))
            return False
        return True

    def check_admin(self):
        """Game chạy bằng quyền admin mà tool thì không: hỏi mở lại tool bằng quyền admin.
        Trả về True nếu dùng tiếp được (không cần quyền admin)."""
        if not (self.window_found and self.window.alive() and self.window.needs_admin()):
            return True
        if messagebox.askyesno(t('title_admin'), t('msg_admin')):
            if relaunch_as_admin():
                self.on_close()
            else:
                messagebox.showerror(t('title_error'), t('admin_relaunch_fail'))
        else:
            self.log(t('warn_prefix', msg=t('warn_admin')), 'warn')
        return False

    def scan(self):
        if self.bot or self.scanning:
            return
        if self.report_making:                  # tự kiểm tra của file báo lỗi có thể đang nối ADB: không mở thêm kết nối
            self.log(t('log_report_making'), 'warn')
            return
        if not self.ready_window() or not self.check_admin() or not self.ensure_game_size():
            return
        self.scanning = True
        self.state_before_scan = self.run_state
        self.run_state = 'scanning'
        self.render_status()
        self.scan_btn.config(state='disabled')
        self.start_btn.config(state='disabled')
        self.device_box.config(state='disabled')    # quét trên máy đang chọn: không đổi máy giữa chừng
        for seg in self.source_btns:                # ... và không đổi Steam / Giả lập giữa chừng
            seg.config(state='disabled')
        self.log(t('log_scanning'))
        # biến Tk: đọc ở luồng giao diện. Bot của lần quét theo công tắc này như khi Bắt đầu (Steam lẫn giả lập)
        restore = self.restore_var.get()

        def work():
            try:
                result = scan_once(self.window, auto_restore=restore,
                                   log=lambda m, level='info': self.q.put(('log', (m, level))))
            except Exception as e:
                result = t('scan_error', e=repr(e))
            self.q.put(('scan_done', result))

        threading.Thread(target=work, daemon=True).start()

    def start(self):
        if self.bot or self.scanning:
            return
        if self.report_making:                  # như scan(): chờ file báo lỗi tạo xong
            self.log(t('log_report_making'), 'warn')
            return
        if not self.ready_window():
            return
        values = {k: parse_int(v.get()) for k, v in self.limit_vars.items()}
        for item, var in self.target_vars.items():     # ô mờ của vật phẩm không tích: không kiểm, không dùng
            if not var.get() and values[BUY_LIMITS[item]] is None:
                values[BUY_LIMITS[item]] = 0
        bad = [k for k in LIMIT_FIELDS if values[k] is None]
        for key in LIMIT_FIELDS:                # tô đỏ đúng ô nhập sai (sửa ô đó thì hết đỏ)
            self.limit_entries[key].config(style='Bad.TEntry' if key in bad else 'TEntry')
        if bad:
            messagebox.showerror(t('title_bad_limits'),
                                 t('msg_bad_limits') + '\n- ' + '\n- '.join(t('lim_' + k) for k in bad))
            return
        limits = Limits(**values)
        targets = {k: v.get() for k, v in self.target_vars.items()}
        if not any(targets.values()):
            messagebox.showerror(t('title_error'), t('err_no_targets'))
            return
        if not (limits.skystone_budget or limits.max_refreshes):
            if not messagebox.askyesno(t('title_no_limit'), t('msg_no_limit')):
                return
        if not self.check_admin() or not self.ensure_game_size():
            return
        self.save_settings()
        try:
            self.bot = ShopBot(self.window, limits, targets, auto_restore=self.restore_var.get(),
                               log=lambda m, level='info': self.q.put(('log', (m, level))),
                               on_stats=lambda s: self.q.put(('stats', s)),
                               on_finish=lambda r: self.q.put(('finish', r)),
                               tap_delay=self.tap_delay_var.get(), tap_offset=self.tap_offset_var.get())
        except Exception as e:
            messagebox.showerror(t('title_error'), t('err_start', e=repr(e)))
            return
        self.run_limits = limits
        self.run_state = 'running'
        self.forget_history_undo()              # lần chạy này sẽ ghi thêm vào history.csv: không hoàn tác lần xoá cũ nữa
        self.show_history_reason()              # khoá nút Xoá / Xoá tất cả tới khi dừng (finish nạp lại lịch sử)
        self.start_btn.config(state='disabled')
        self.scan_btn.config(state='disabled')
        self.stop_btn.config(state='normal')
        self.pause_btn.config(state='normal', text=t('btn_pause'))
        self.show_actions(True)
        self.lock_settings(True)
        if self.pin_var.get():
            self.pin_game(True)                 # game mở lại sau khi tool ghim thì cửa sổ mới chưa được ghim
        w, h = self.window_size
        if self.emulator_mode():
            self.remember_devices()
        # serial máy Android thật hiện là <device> (giả lập giữ nguyên): số máy không vào nhật ký / báo lỗi
        where = (f'{self.window.emulator} ({device_text(self.window.serial)}, {w} × {h})' if self.emulator_mode()
                 else f'Steam ({w} × {h})')
        self.log(t('log_source', where=where))
        self.bot.start()
        self.render_stats(self.bot.stats)
        self.render_bar()
        if self.tracker_var.get():
            self.show_tracker()

    def lock_settings(self, locked):
        """Khoá các ô cài đặt khi bot đang chạy (bot đã đọc cài đặt lúc bấm Bắt đầu, sửa giữa chừng không có tác dụng)."""
        for widget, normal in self._settings_widgets:
            widget.config(state='disabled' if locked else normal() if callable(normal) else normal)
        for hint in self._hints:
            hint.refresh()

    # ------------------------------------------------------------ ô giới hạn
    def show_limits_help(self):
        messagebox.showinfo(t('title_limits_help'), t('msg_limits_help'), parent=self.root)

    def show_tap_help(self):
        messagebox.showinfo(t('title_tap_help'), t('msg_tap_help'), parent=self.root)

    @staticmethod
    def on_screen(x, y):
        import win32api
        left, top = win32api.GetSystemMetrics(76), win32api.GetSystemMetrics(77)      # SM_X/YVIRTUALSCREEN
        width, height = win32api.GetSystemMetrics(78), win32api.GetSystemMetrics(79)  # SM_CX/CYVIRTUALSCREEN
        return left <= x < left + width - 100 and top <= y < top + height - 100

    def stop(self):
        if not self.bot or self.run_state == 'stopping':
            return
        self.bot.stop()
        self.log(t('log_stopping'))
        self.stop_btn.config(state='disabled')
        self.pause_btn.config(state='disabled')
        if self.tracker:
            self.tr_stop.config(state='disabled')
            self.tr_pause.config(state='disabled')
        self.run_state = 'stopping'
        self.render_status()

    def toggle_pause(self):
        """Tạm dừng (ở điểm an toàn kế tiếp, không bao giờ giữa lúc mua) / chạy tiếp. Giữ nguyên số liệu và giới hạn."""
        if not self.bot or self.run_state == 'stopping':
            return
        if self.bot.pause_requested:
            self.bot.resume()
        else:
            self.bot.pause()
        self.update_pause_btn()
        self.render_status()

    def update_pause_btn(self):
        paused = bool(self.bot and self.bot.pause_requested)
        self.pause_btn.config(text=t('btn_resume' if paused else 'btn_pause'))
        if self.tracker:
            self.tr_pause.config(image=self.skin.bar_image('play' if paused else 'pause'))

    def on_close(self):
        """Đang chạy thì yêu cầu dừng và chờ bot hoàn tất thao tác dở dang + ghi lịch sử rồi mới đóng."""
        self.save_settings()
        if self.bot and self.bot.thread and self.bot.thread.is_alive():
            if self.closing_since is None:
                self.closing_since = time.time()
                self.bot.stop()
                self.log(t('log_closing'))
            if time.time() - self.closing_since < CLOSE_WAIT:
                self.root.after(200, self.on_close)
                return
        if self.window.alive():
            self.pin_game(False)                # đóng tool: trả cửa sổ game về trạng thái trước khi ghim
        if hasattr(self.window, 'close'):
            self.window.close()                 # giả lập: đóng phiên adb shell mở sẵn
        self.root.destroy()

    def apply_pin(self):
        if not self.window.alive() and not self.find_window():
            return
        if not self.pin_game(self.pin_var.get()):
            self.log(t('pin_fail'), 'warn')

    def pin_game(self, on):
        """Ghim cửa sổ game; bỏ ghim = trả về đúng trạng thái trước khi tool ghim lần đầu."""
        hwnd = self.window.hwnd
        if not hwnd:
            return False                        # giả lập chưa tìm thấy cửa sổ
        if on:
            remember_topmost(hwnd, self.window.is_topmost())
            self._pinned.add(hwnd)
            return self.window.set_topmost(True)
        if hwnd not in self._pinned:
            return True                         # tool chưa từng ghim cửa sổ này: không đụng tới
        self._pinned.discard(hwnd)
        before = topmost_before(hwnd)
        return before is None or self.window.set_topmost(before)

    # ------------------------------------------------------------ báo lỗi / góp ý
    def open_report(self, kind='bug'):
        """Cửa sổ Báo lỗi ('bug') / Góp ý ('idea') của shared/report.py: nút con bọ / bong bóng thoại ở góc trên. Người chơi xem hết thông tin trước khi gửi; tool không tự gửi gì."""
        if kind == 'bug':
            self.save_settings()            # file báo lỗi đọc cài đặt đã lưu: lưu trước cho khớp với giao diện lúc này
        return report.open_report(self.root, kind, self.report_ctx, self.skin.colors, i18n.get_language())

    def busy(self):
        """Bot đang chạy hoặc đang quét thử: cửa sổ Báo lỗi không tự kiểm tra lại (không mở thêm kết nối ADB), không mời
        báo lỗi bằng hộp thoại đè lên game."""
        return bool(self.bot or self.scanning)

    def report_details(self):
        """Các dòng riêng của Secret Shop trong phần thông tin kỹ thuật (nhãn tiếng Anh): game ở đâu và cỡ, cách chụp /
        bấm, trạng thái, lý do dừng gần nhất, tuỳ chọn. Không có số serial của máy Android thật, tài khoản hay tên trong
        game. Chạy ở luồng giao diện (lúc mở cửa sổ)."""
        w = self.window

        def on(var):
            return 'on' if var.get() else 'off'
        lines = [('Tool window', 'inside Arkysuite' if self.hub else 'standalone')]
        if self.emulator_mode():
            where = (f'emulator {w.emulator}' if self.window_found
                     else f'emulator not connected ({"searching" if self.searching else w.problem or "not found"})')
            size = f'screen {w.size[0]} x {w.size[1]}' if w.size[0] else 'screen size unknown'
            if w.frame_width:
                size += f', frame {w.frame_width} px'
            capture = w.methods.get('capture') or 'not chosen yet'
            if w.methods.get('capture_ms') is not None:
                capture += f' ({numfmt.number(w.methods["capture_ms"])} ms)'
            lines += [('Game', f'{where}, {size}'), ('Capture', capture), ('Input', w.methods.get('touch') or 'not chosen yet'),
                      ('ADB', f'{w.transport or "not connected"}, address {"typed" if w.wanted else "automatic"}')]
        else:
            found = self.window_found and w.alive()
            where = (f'Steam, window {self.window_size[0]} x {self.window_size[1]}, content {w.content_width()} px'
                     if found else 'Steam, game window not found')
            lines += [('Game', where), ('Capture', 'PrintWindow'), ('Input', 'PostMessage')]
        status = self.last_stats.status if self.last_stats is not None and self.run_state == 'running' else None
        lines += [('Run state', self.run_state + (f' ({status})' if status else '')),
                  ('Last stop', next(iter(self.history_reasons.values()), '') or 'none'),
                  ('Options', f'random tap delay {on(self.tap_delay_var)}, random tap '
                              f'offset {on(self.tap_offset_var)}, restore minimized game {on(self.restore_var)}')]
        return [(label, self.hide_devices(str(value))) for label, value in lines]

    def report_log_tail(self):
        """Các dòng cuối của nhật ký cho báo lỗi (luồng giao diện), số serial máy Android thật đã thay."""
        lines = self.log_box.get('1.0', 'end-1c').splitlines()[-report.LOG_LINES:]
        return self.hide_devices('\n'.join(lines))

    def hide_devices(self, text):
        """Số serial của máy Android thật (không phải giả lập) -> <device> trong chữ của báo lỗi: các máy dò thấy ở lần
        tìm gần nhất, địa chỉ tự nhập, mọi máy đã thấy trong lần chạy tool này (remember_devices: lần tìm mới đã thay máy
        cũ mà nhật ký còn serial cũ), và máy nêu trong lỗi của adb (device '...'). Không đụng Tk: chạy được ở luồng riêng."""
        w = self.emu_window
        seen = self._seen_serials | {s for _, s in w.devices} | {w.serial, w.wanted}
        for serial in sorted(seen, key=lambda s: -len(s or '')):
            if serial and device_text(serial) != serial:
                text = re.sub(rf'(?<![\w.:-]){re.escape(serial)}(?![\w.:-])', '<device>', text)
        return ADB_DEVICE.sub(lambda m: m.group(1) + device_text(m.group(2)) + m.group(3), text)

    def remember_devices(self):
        """Thêm số serial máy Android thật của lần tìm / máy đang chọn / địa chỉ tự nhập vào _seen_serials (cả lần chạy
        tool): gọi sau mỗi lần tìm (find_game), chọn máy, đổi địa chỉ ADB và lúc Bắt đầu."""
        w = self.emu_window
        found = {s for _, s in w.devices} | {w.serial, w.wanted}
        self._seen_serials = self._seen_serials | {s for s in found if s and device_text(s) != s}

    def files_for_report(self, pictures):
        """ctx['make_file'] của cửa sổ Báo lỗi (luồng riêng): bot đang chạy / đang quét thử thì không tự kiểm tra lại.
        Trong lúc tạo (report_making), Bắt đầu / Quét thử bị từ chối: bot không chạy song song với lần tự kiểm tra đang
        nối ADB (tự kiểm tra chỉ xem bot có chạy không một lần, lúc bắt đầu)."""
        self.report_making = True
        try:
            return report_files(pictures, live=not self.busy(), hide=self.hide_devices)
        finally:
            self.report_making = False

    def report_error(self, exc, val, tb):
        """Lỗi bất ngờ trong giao diện (callback của Tk): ghi logs/app_error.log như các tool khác (chạy bằng pythonw không
        có console) và một dòng đỏ trong nhật ký, rồi mời báo lỗi một lần mỗi lần chạy (report.ask_after_error). Bot đang
        chạy thì chỉ ghi, không bật hộp nào đè lên game (Secret Shop chưa từng có hộp báo lỗi riêng). Cùng một lỗi lặp lại
        liền (vd. mỗi lần poll) chỉ ghi lần đầu."""
        text = ''.join(traceback.format_exception(exc, val, tb))
        if text == self._error_seen:
            return
        self._error_seen = text
        try:
            os.makedirs(e7bot.LOGS, exist_ok=True)
            with open(os.path.join(e7bot.LOGS, 'app_error.log'), 'a', encoding='utf-8') as f:
                f.write(f'--- {time.strftime("%Y-%m-%d %H:%M:%S")}\n{text}\n')
        except OSError:
            pass
        if sys.stderr:                      # như trước (Tk in ra stderr): trong cửa sổ chung là logs/secret-shop.log
            try:
                sys.stderr.write('Exception in Tkinter callback\n' + text)
            except (OSError, ValueError):
                pass
        frames = ''.join(traceback.format_list(traceback.extract_tb(tb)[-3:]))      # loại lỗi, nội dung, 3 bước cuối
        self.last_error = ''.join(traceback.format_exception_only(exc, val)).strip() + '\n' + frames.rstrip()
        short = f'{exc.__name__}: {val}'
        try:
            self.log(t('err_app', e=short), 'error')
            report.ask_after_error(self.root, self.report_ctx, self.skin.colors, i18n.get_language(), short)
        except Exception:                   # cửa sổ đang đóng...: lỗi đã nằm trong app_error.log
            pass

    def open_data_folder(self):
        os.makedirs(e7bot.DATA, exist_ok=True)
        try:
            os.startfile(e7bot.DATA)
        except OSError as e:
            self.log(t('err_open_data', e=e), 'warn')

    # ------------------------------------------------------------ thanh theo dõi thu nhỏ
    def show_tracker(self):
        """Ẩn cửa sổ chính, hiện thanh nhỏ luôn nằm trên cùng (số món đã mua, Skystone, thời gian còn lại, nút Dừng)."""
        if self.tracker or not self.bot:
            return
        self.tracker_pos = [self.root.winfo_x(), self.root.winfo_y()]
        tr = tk.Toplevel(self.root)
        tr.title(TITLE)
        tr.resizable(False, False)
        tr.attributes('-topmost', True)
        # cửa sổ thường (không phải toolwindow): có nút thu nhỏ + có trên taskbar để mở lại sau khi thu nhỏ
        frame = ttk.Frame(tr, padding=(10, 6))
        frame.pack(fill='both', expand=True)
        self.tr_status = ttk.Label(frame, text='', style='muted.Pill.TLabel')
        self.tr_status.pack(side='left', padx=(0, 6))
        self.tr_items = {}
        for key in list(ITEMS) + ['skystone']:
            # icon sát số của nó, các cặp icon-số cách nhau rộng hơn: không đọc nhầm số sang icon kế bên (Đại ca 08/12)
            self.tr_items[key] = ttk.Label(frame, image=self.icon(key, 16, gap=1), compound='left')
            self.tr_items[key].pack(side='left', padx=(14 if self.tr_items else 6, 0))
        self.tr_time = ttk.Label(frame, text='', style='Muted.TLabel')     # thời gian đã chạy
        self.tr_time.pack(side='left', padx=(10, 10))
        # 3 nút cùng chiều cao (fill='y'): Tạm dừng / Chạy tiếp, Dừng, mở lại cửa sổ đầy đủ
        ttk.Button(frame, image=self.skin.bar_image('expand'), style='Icon.TButton',
                   command=self.hide_tracker).pack(side='right', fill='y')
        self.tr_stop = ttk.Button(frame, text=t('btn_stop'), command=self.stop, style='Danger.TButton')
        self.tr_stop.pack(side='right', fill='y', padx=(0, 6))
        self.tr_pause = ttk.Button(frame, image=self.skin.bar_image('pause'), style='Icon.TButton',
                                   command=self.toggle_pause)
        self.tr_pause.pack(side='right', fill='y', padx=(0, 6))
        if self.run_state == 'stopping':
            self.tr_stop.config(state='disabled')
            self.tr_pause.config(state='disabled')
        tr.protocol('WM_DELETE_WINDOW', self.hide_tracker)
        pos = self.settings.get('tracker_pos')      # chỗ người dùng đã kéo thanh theo dõi tới lần trước
        if not (isinstance(pos, list) and len(pos) == 2 and self.on_screen(*pos)):
            pos = [self.root.winfo_x(), self.root.winfo_y()]
        tr.geometry(f'+{pos[0]}+{pos[1]}')
        self.tracker = tr
        self.update_pause_btn()
        tr.configure(bg=self.palette()['bg'])
        dark_title_bar(tr, self.theme_var.get() == 'dark')
        self.root.withdraw()
        self.render_stats(self.last_stats)

    def tracker_position(self):
        if self.tracker:
            return [self.tracker.winfo_x(), self.tracker.winfo_y()]
        return self.settings.get('tracker_pos')

    def hide_tracker(self):
        """Đóng thanh theo dõi, hiện lại cửa sổ chính (bot vẫn chạy nếu chưa dừng)."""
        if not self.tracker:
            return
        self.settings['tracker_pos'] = [self.tracker.winfo_x(), self.tracker.winfo_y()]
        self.tracker.destroy()
        self.tracker = None
        self.root.deiconify()
        self.root.lift()

    # ------------------------------------------------------------ cập nhật UI
    def poll(self):
        try:
            self.handle_queue()
        finally:                                # lỗi khi xử lý một sự kiện không được làm giao diện ngừng cập nhật
            self.root.after(250, self.poll)

    def handle_queue(self):
        try:
            while True:
                kind, data = self.q.get_nowait()
                if kind == 'log':
                    self.log(*data)
                elif kind == 'stats':
                    self.render_stats(data)
                elif kind == 'hotkey':
                    self.stop()
                elif kind == 'scan_done':
                    self.scanning = False
                    self.run_state = self.state_before_scan
                    self.render_status()
                    self.log(data)
                    if not self.bot:
                        self.scan_btn.config(state='normal')
                        self.start_btn.config(state='normal')
                        self.device_box.config(state='readonly')
                        for seg in self.source_btns:
                            seg.config(state='normal')
                elif kind == 'finish':
                    self.finish()
        except queue.Empty:
            pass
        if self.bot:
            self.render_stats(self.bot.stats)

    def finish(self):
        stats, failed = self.bot.stats, self.bot.failed
        user_stop = self.run_state == 'stopping'     # người dùng tự bấm Dừng (đang ngồi ở máy): đọc trước khi ghi đè
        self.bot = None
        self.run_state = 'failed' if failed else 'done'
        self.render_stats(stats)                # bot đã dừng: không còn hiện "còn ~..."
        self.start_btn.config(state='normal')
        self.scan_btn.config(state='normal')
        self.stop_btn.config(state='disabled')
        self.pause_btn.config(state='disabled', text=t('btn_pause'))
        self.lock_settings(False)
        self.show_actions(False)
        self.render_bar()
        self.hide_tracker()
        self.render_status()
        self.load_history()
        # âm báo: lỗi -> âm lỗi (kể cả đã bấm Dừng trước đó); xong bình thường -> âm xong; người dùng tự dừng -> im lặng
        if self.sound_var.get():
            if failed:
                play_sound(False)
            elif not user_stop:
                play_sound(True)
        flash_taskbar(ctypes.windll.user32.GetAncestor(self.root.winfo_id(), 2))     # GA_ROOT: cửa sổ ngoài cùng

    def render_status(self):
        state = self.run_state
        status = self.last_stats.status if self.last_stats is not None else None
        if state == 'running' and status in ('paused', 'pointer', 'wait_minimized', 'wait_offscreen', 'wait_small'):
            state = status
        elif state == 'running' and self.bot is not None and self.bot.pause_requested:
            state = 'pausing'                   # đã bấm Tạm dừng, đang làm nốt thao tác dở
        style = f'{STATUS_COLORS[state]}.Pill.TLabel'      # nhãn viên thuốc: nền nhạt + chữ cùng màu trạng thái
        self.status_label.config(text='● ' + t('status_' + state), style=style)
        if self.hub:
            self.hub.report(status=[STATUS_COLORS[state], t('status_' + state)], busy=bool(self.bot or self.scanning))
        if self.tracker:
            self.tr_status.config(text='● ' + t('status_' + state), style=style)

    def fit_sky_card(self):
        """Ô "Skystone đã tiêu": đủ chỗ thì hiện "414 / 1,000", ô hẹp (cửa sổ nhỏ) thì chỉ hiện "414"."""
        if not self._sky_text:
            return
        full, short = self._sky_text
        label = self.card_values['sky']
        room = label.winfo_width()      # chỗ thật của số trong ô (không phụ thuộc chữ đang hiện)
        font = tkfont.Font(root=self.root, font=ttk.Style(self.root).lookup('CardValue.TLabel', 'font'))
        text = full if room <= 1 or font.measure(full) <= room else short
        if label.cget('text') != text:
            label.config(text=text)

    def render_stats(self, s):
        self.last_stats = s
        self.render_status()
        if s is None:
            for label in self.card_values.values():
                label.config(text='0')
            self._sky_text = None
            self.card_values['time'].config(text='00:00')
            self.progress.config(value=0)
            self.progress_label.config(text=t('prog_idle'))
            self.now_frame.pack_forget()
            return
        L = self.run_limits
        sky_cap = L.skystone_budget or L.max_refreshes * e7bot.REFRESH_COST
        self.card_values['time'].config(text=clock(s.elapsed()))
        self._sky_text = (f'{s.skystone_spent:,}' + (f' / {sky_cap:,}' if sky_cap else ''), f'{s.skystone_spent:,}')
        self.fit_sky_card()
        for key in ITEMS:
            self.card_values[key].config(text=str(s.bought[key]))
        fraction, eta, total = e7bot.run_estimate(s, L)
        self.progress.config(value=fraction or 0)
        parts = [t('prog_refresh_of', n=s.refreshes, total=total) if total else t('prog_refresh', n=s.refreshes)]
        if s.refreshes:
            parts.append(t('prog_rate', sec=s.elapsed() / s.refreshes))
        if self.bot:
            parts.append(t('prog_eta', eta=duration(eta)) if eta is not None else t('prog_eta_wait'))
        self.progress_label.config(text=' · '.join(parts))
        self.now_gold.config(text=e7bot._fmt(s.gold))
        self.now_sky.config(text=e7bot._fmt(s.skystone))
        self.now_spent.config(text=compact(s.gold_spent) or '0')
        if not self.now_frame.winfo_manager():
            self.now_frame.pack(anchor='w', before=self.tabs)
        if self.tracker:
            for key in ITEMS:
                self.tr_items[key].config(text=str(s.bought[key]))
            self.tr_items['skystone'].config(text=f'{s.skystone_spent:,}' + (f'/{sky_cap:,}' if sky_cap else ''))
            self.tr_time.config(text=clock(s.elapsed()))

    def load_history(self):
        self.history.delete(*self.history.get_children())
        self.history_reasons, self.history_rows = {}, {}
        rows = e7bot.read_history(limit=None)     # đọc history.csv một lần: 200 dòng mới nhất cho bảng, tất cả cho dòng tổng
        for row in rows[:200]:
            when, minutes, refresh, sky, gold, cov, mys, fp, reason = row
            try:
                gold = compact(int(gold)) or '0'
            except ValueError:
                pass
            iid = self.history.insert('', 'end', values=(when[:16], minutes, refresh, sky, gold, cov, mys, fp))
            self.history_reasons[iid], self.history_rows[iid] = reason, row
        self.totals = e7bot.history_totals(rows)
        # chưa có lần chạy: bỏ dải trống của dòng tổng, hiện chữ giữa bảng; có thì dòng tổng về lại trên bảng
        if rows:
            self.history_empty.place_forget()
            if not self.history_totals.winfo_manager():
                self.history_totals.pack(side='top', fill='x', before=self.history_scroll)
        else:
            self.history_totals.pack_forget()
            self.history_empty.place(in_=self.history, relx=.5, rely=.5, anchor='center')
            self.history_empty.lift()
        self.render_totals()
        self.show_history_reason()

    # ------------------------------------------------------------ xoá lịch sử
    def update_history_buttons(self):
        """Xoá: khi có dòng đang chọn; Xoá tất cả: khi có lần chạy; cả hai khoá khi bot đang chạy (bot ghi thêm một dòng
        vào history.csv lúc dừng). Chú thích nói nút làm gì, hoặc vì sao nút đang tắt."""
        idle, selected = not self.bot, bool(self.history.selection())
        self.hist_delete_btn.state(['!disabled' if idle and selected else 'disabled'])
        self.hist_delete_all_btn.state(['!disabled' if idle and self.history_rows else 'disabled'])
        if not idle:
            tips = t('tip_hist_running'), t('tip_hist_running')
        else:
            tips = (t('tip_hist_delete') if selected else t('tip_hist_pick_first'),
                    t('tip_hist_delete_all') if self.history_rows else t('tip_hist_none'))
        self.hist_tips[0].text, self.hist_tips[1].text = tips

    def on_history_select(self):
        """Chọn dòng khác: dòng "Đã xoá ... / Hoàn tác" của lần xoá trước biến mất (chỉ khi người dùng chọn dòng: bảng
        được nạp lại sau khi xoá cũng phát <<TreeviewSelect>> với lựa chọn rỗng, Hoàn tác thì chọn lại đúng các dòng vừa
        khôi phục)."""
        selected = self.history.selection()
        if selected and set(selected) != self.history_marked:
            self.forget_history_undo()
        self.show_history_reason()

    def forget_history_undo(self):
        self.history_undo = self.history_note = None
        self.history_marked = set()

    def history_menu(self, event):
        """Menu chuột phải trên bảng: chỉ Xoá các dòng đang chọn ("Xoá 3 lần chạy" khi chọn nhiều). Bấm phải vào một dòng
        chưa chọn thì chọn riêng dòng đó trước (như Windows Explorer). Xoá tất cả không có ở đây: lệnh đó xoá cả các lần
        chạy bảng không hiện, chỉ có ở nút trên bảng."""
        row = self.history.identify_row(event.y)
        if row and row not in self.history.selection():
            self.history.selection_set(row)
            self.history.focus(row)
        selected = self.history.selection()
        if not selected:                        # bấm phải vào chỗ trống, chưa chọn dòng nào: không có gì để xoá
            return 'break'
        self.update_history_buttons()
        c = self.skin.colors
        if self.history_popup is None:          # một menu dùng lại (mỗi lần bấm phải không tạo thêm widget)
            self.history_popup = tk.Menu(self.history, tearoff=0, bd=0)
        menu = self.history_popup
        menu.config(bg=c['card'], fg=c['fg'], activebackground=c['hover'], activeforeground=c['fg'],
                    disabledforeground=c['disabled'])          # theo màu nền hiện tại
        menu.delete(0, 'end')
        label = t('menu_hist_delete_n', n=len(selected)) if len(selected) > 1 else t('btn_hist_delete')
        menu.add_command(label=label, command=self.delete_selected_history, accelerator='Del',
                         state='disabled' if self.bot else 'normal')
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
        return 'break'

    def delete_selected_history(self):
        selected = self.history.selection()
        if self.bot or not selected:
            return
        self.delete_history_rows([self.history_rows[iid] for iid in selected if iid in self.history_rows], undo=True)

    def ask_delete_all(self):
        """Hỏi lại trước khi xoá tất cả (hộp thoại cùng màu tool, nút Huỷ được chọn sẵn). Test thay hàm này."""
        T = self.totals or {'runs': 0, 'refresh': 0}
        return confirm(self.root, self.skin.colors, t('title_delete_all'),
                       t('msg_delete_all_one' if T['runs'] == 1 else 'msg_delete_all', runs=T['runs'], refresh=T['refresh']),
                       t('btn_delete_all'), t('btn_cancel'))

    def delete_all_history(self):
        if self.bot or not self.history_rows or not self.ask_delete_all():
            return
        self.delete_history_rows(e7bot.read_history(limit=None), undo=True)     # Hoàn tác được như xoá từng dòng

    def delete_history_rows(self, rows, undo):
        """Xoá `rows` khỏi file lịch sử rồi nạp lại bảng và số tổng. `undo`: giữ ảnh chụp trước khi xoá (và các dòng đã
        xoá) để nút Hoàn tác ghi lại như cũ rồi chọn lại các dòng đó."""
        try:
            before, after, removed = e7bot.delete_history(rows)
        except PermissionError:
            messagebox.showerror(t('title_error'), t('err_history_locked'), parent=self.root)
            return
        except OSError as e:
            messagebox.showerror(t('title_error'), t('err_history_delete', e=e), parent=self.root)
            return
        first = min((self.history.index(iid) for iid in self.history.selection()), default=0)
        self.forget_history_undo()
        if rows and not removed:                # file đã bị sửa ngoài tool (Excel lưu lại...) từ lúc bảng được nạp
            self.load_history()
            self.history.focus_set()
            messagebox.showerror(t('title_error'), t('err_history_stale'), parent=self.root)
            return
        self.history_undo = (before, after, removed, rows) if undo and removed else None
        self.history_note = ('deleted', removed)
        self.load_history()
        # nút Xoá vừa tắt: bàn phím quay về bảng, đứng ở dòng ngay sau chỗ vừa xoá (mũi tên / Delete / Ctrl+Z dùng tiếp được)
        kids = self.history.get_children()
        if kids:
            self.history.focus(kids[min(first, len(kids) - 1)])
        self.history.focus_set()

    def undo_history_delete(self):
        if self.bot or not self.history_undo:
            return
        before, after, removed, rows = self.history_undo
        try:
            ok = e7bot.restore_history(before, after)
        except PermissionError:
            messagebox.showerror(t('title_error'), t('err_history_locked'), parent=self.root)
            return
        except OSError as e:
            messagebox.showerror(t('title_error'), t('err_history_delete', e=e), parent=self.root)
            return
        self.forget_history_undo()
        if not ok:
            messagebox.showerror(t('title_error'), t('err_history_changed'), parent=self.root)
            self.load_history()
            self.history.focus_set()
            return
        self.history_note = ('restored', removed)
        self.load_history()
        # chọn lại các lần chạy vừa khôi phục và cuộn tới đó: thấy ngay chúng đã về chỗ cũ
        want = collections.Counter(tuple(row) for row in rows)
        back = []
        for iid, row in self.history_rows.items():
            if want[tuple(row)] > 0:
                want[tuple(row)] -= 1
                back.append(iid)
        self.history_marked = set(back)
        if back:
            self.history.selection_set(back)
            self.history.focus(back[0])
            self.history.see(back[0])
        self.history.focus_set()
        self.show_history_reason()
        # các <<TreeviewSelect>> của lần nạp lại / chọn lại ở trên chạy trước (idle chạy khi hàng đợi trống); sau đó bấm vào
        # dòng nào, kể cả dòng vừa khôi phục, cũng hiện lý do dừng của dòng đó như thường
        self.history.after_idle(lambda: setattr(self, 'history_marked', set()))

    def render_totals(self):
        """Hai dòng tổng cộng mọi lần chạy ở tab Lịch sử, kèm trung bình bao nhiêu Skystone ra một lần mua mỗi món."""
        T = self.totals
        if not T or not T['runs']:
            self.history_totals.config(text='')
            return
        line1 = t('hist_totals', runs=T['runs'], refresh=T['refresh'], sky=T['sky'], gold=compact(T['gold']) or '0')
        items = []
        for key in ITEMS:
            n = T[key]
            items.append(f'{CARD_NAMES[key]} {n:,}' + (' ' + t('hist_per', per=round(T['sky'] / n)) if n else ''))
        self.history_totals.config(text=line1 + '\n' + ' · '.join(items))

    def show_history_reason(self):
        """Dòng chữ dưới bảng: lý do dừng của dòng đang chọn, số dòng đang chọn, hoặc "Đã xoá N lần chạy" (+ nút Hoàn
        tác) / "Đã khôi phục N lần chạy" ngay sau khi xoá / hoàn tác; nút Xoá / Xoá tất cả theo đó."""
        selected = self.history.selection()
        if self.history_note and (not selected or set(selected) == self.history_marked):
            kind, n = self.history_note
            if kind == 'deleted':
                text = t('hist_deleted_one' if n == 1 else 'hist_deleted', n=n)
            else:
                text = t('hist_restored_one' if n == 1 else 'hist_restored', n=n)
        elif len(selected) > 1:
            text = t('hist_selected', n=len(selected))
        elif selected:
            text = self.history_reasons.get(selected[0], '')
        else:
            text = t('hist_pick') if self.history_reasons else ''      # trống: chữ mờ giữa bảng đã báo
        self.history_reason.config(text=text)
        if self.history_undo and not selected and not self.bot:
            if not self.undo_btn.winfo_manager():
                self.undo_btn.pack(side='left', padx=(8, 0), after=self.history_reason)
        elif self.undo_btn.winfo_manager():
            self.undo_btn.pack_forget()
        self.update_history_buttons()

    def log(self, msg, level='info'):
        """Thêm một dòng vào nhật ký: giờ màu xám, nội dung tô màu theo loại (mua / cảnh báo / lỗi / xong)."""
        m = re.match(r'\[(\d\d:\d\d:\d\d)\] ', msg)
        stamp, text = (m.group(1), msg[m.end():]) if m else (time.strftime('%H:%M:%S'), msg)
        at_end = self.log_box.yview()[1] >= 0.999       # đang kéo lên đọc dòng cũ thì không giật về cuối
        self.log_box.config(state='normal')
        self.log_box.insert('end', stamp + '  ', 'time')
        self.log_box.insert('end', text + '\n', level if level in LOG_COLORS else 'info')
        if at_end:
            self.log_box.see('end')
        self.log_box.config(state='disabled')

    def run(self):
        self.root.after(300, self.check_admin)
        self.root.mainloop()


def selftest():
    """--selftest: kiểm tra bản cài (ảnh mẫu, cửa sổ game; chỉ chụp màn hình, không bấm gì),
    ghi kết quả ra selftest.txt trong thư mục dữ liệu. Trả về mã thoát 0 nếu ảnh mẫu tải được."""
    lines = [f'{TITLE} (Arkysuite {VERSION})', f'frozen={getattr(sys, "frozen", False)} code={e7bot.ROOT} '
             f'data={e7bot.DATA}']
    vision = None
    try:
        vision = e7bot.Vision()
        lines.append(f'assets: OK ({len(vision.numbers.Y)} digit samples, '
                     f'{len(vision.numbers.glyphs.templates)} glyph templates)')
    except Exception as e:
        lines.append(f'assets: ERROR {e!r}')
    lines.append(f'tool elevated: {e7bot.self_elevated()}')
    try:
        emus = detect_emulators()
        lines.append('emulators: ' + (', '.join(f"{e['name']} (adb {'OK' if e['adb'] else 'missing'})" for e in emus)
                                      or 'none running'))
        if emus:
            emu = AdbGame(base=(e7bot.BASE_W, e7bot.BASE_H))
            if emu.find(emus):
                img = emu.capture()
                lines.append(f'emulator: {emu.emulator} {device_text(emu.serial)} {emu.size[0]}x{emu.size[1]} '
                             f'game open={emu.game_open()} shop={vision.is_shop(img) if img is not None and vision else None}')
            else:
                lines.append(f'emulator: not connected ({emu.problem})')
            emu.close()
    except Exception as e:
        lines.append(f'emulator: ERROR {e!r}')
    win = GameWindow()
    if not win.find():
        lines.append('game window: not found')
    else:
        lines.append(f'game needs admin: {win.needs_admin()}')
        img = win.capture()
        if img is None or vision is None:
            lines.append('game window: found, cannot capture (minimized / off-screen?)')
        else:
            shop = vision.is_shop(img)
            gold = stone = None
            deadline = time.time() + 3      # vệt sáng nền có lúc che số: đọc nhiều khung
            while img is not None and time.time() < deadline and (gold is None or stone is None):
                g, s = vision.read_resources(img)
                gold = g if gold is None else gold
                stone = s if stone is None else stone
                img = win.capture()
            lines.append(f'game window: {win.content_width()}px, secret shop={shop}, gold/skystone={(gold, stone)}')
    os.makedirs(e7bot.DATA, exist_ok=True)
    with open(os.path.join(e7bot.DATA, 'selftest.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    return 0 if vision is not None else 1


def device_text(serial):
    """Số serial ADB trong chữ của báo lỗi / tự kiểm tra: của giả lập (emulator-5554, 127.0.0.1:5555) thì giữ, của máy
    Android thật (số máy, địa chỉ mạng) thì <device>."""
    return serial if serial and report.EMULATOR_SERIAL.fullmatch(serial) else '<device>'


def report_settings(settings):
    """Cài đặt cho file báo lỗi: chỉ các khoá REPORT_SETTINGS, giá trị đúng / sai, số hoặc lựa chọn đã biết; chữ khác thành
    <text> (report.settings_text). Địa chỉ ADB tự nhập chỉ hiện khi là địa chỉ của giả lập."""
    flat = dict(settings)
    for group in ('targets', 'limits', 'planner'):
        flat.update({f'{group}.{k}': v for k, v in (settings.get(group) or {}).items()})
    if isinstance(settings.get('window_size'), list):
        flat['window_size'] = size_text(settings['window_size'])
    adb = str(settings.get('adb_serial') or '')
    flat['adb_address'] = device_text(adb) if adb else 'automatic'
    hotkey = settings.get('hotkey')
    try:
        parse_hotkey(hotkey)                # phím tắt hợp lệ (chọn bằng cách nhấn phím, không phải chữ gõ tay): hiện ra
    except (ValueError, AttributeError):
        hotkey = DEFAULT_HOTKEY
    choices = {'source': ('steam', 'emulator'), 'theme': THEMES, 'language': tuple(i18n.LANGUAGES),
               'window_size': [size_text(s) for s in WINDOW_SIZES], 'hotkey': (DEFAULT_HOTKEY, hotkey),
               'adb_address': (flat['adb_address'],)}
    return report.settings_text(flat, REPORT_SETTINGS, choices)


def report_files(pictures, live=True, hide=None):
    """Các file của file báo lỗi (ctx['make_file'] của cửa sổ Báo lỗi; chạy ở luồng riêng, không đụng Tk): selftest.txt
    (tự kiểm tra mới, chỉ khi `live`: bot đang chạy thì không, để không mở thêm kết nối ADB), cài đặt đã lưu
    (report_settings), history.csv, cuối app_error.log, 5 log chạy gần nhất; tích `pictures` thì thêm 20 ảnh lỗi gần nhất,
    ảnh lúc lỗi của 2 lần chạy gần nhất và 60 ảnh chẩn đoán mới nhất (report.make_zip lấy ảnh mới trước tới khi đủ cỡ).
    `hide`: thay số serial máy Android thật trong chữ (file nào có thay thì chép ra reports/parts). report.make_zip che
    tiếp tên người dùng, thư mục... Trả về [(tên trong zip, đường dẫn, là chữ?)]."""
    logs, parts = e7bot.LOGS, os.path.join(e7bot.DATA, 'reports', 'parts')
    shutil.rmtree(parts, ignore_errors=True)       # phần của lần trước
    os.makedirs(parts, exist_ok=True)

    def newest(pattern, n):
        return sorted(glob.glob(pattern), key=os.path.getmtime)[-n:]

    def text_file(arc, path):
        try:
            with open(path, encoding='utf-8', errors='replace') as f:
                value = f.read()
        except OSError:
            return None
        clean = hide(value) if hide else value
        if clean != value:
            path = os.path.join(parts, arc.replace('/', '_'))
            with open(path, 'w', encoding='utf-8') as f:
                f.write(clean)
        return arc, path, True
    files = []
    if live:
        path = os.path.join(e7bot.DATA, 'selftest.txt')
        try:
            selftest()
        except Exception as e:              # tự kiểm tra hỏng: vẫn tạo được file báo lỗi, kèm lỗi đó
            path = os.path.join(parts, 'selftest.txt')
            with open(path, 'w', encoding='utf-8') as f:
                f.write(f'self-test failed: {e!r}\n')
        files.append(text_file('selftest.txt', path))
    try:
        with open(SETTINGS, encoding='utf-8') as f:
            saved = clean_settings(json.load(f))
    except (OSError, ValueError):
        saved = {}
    with open(os.path.join(parts, 'settings.txt'), 'w', encoding='utf-8') as f:
        f.write(report_settings(saved) + '\n')
    files.append(('settings.txt', os.path.join(parts, 'settings.txt'), True))
    for path in ([os.path.join(logs, name) for name in ('history.csv', e7bot.HISTORY_PENDING, 'app_error.log')]
                 + newest(os.path.join(logs, 'run_*.log'), 5)):
        if os.path.isfile(path):
            files.append(text_file('logs/' + os.path.basename(path), path))
    if pictures:
        picked = newest(os.path.join(logs, '*.png'), 20)
        folders = [d for d in sorted(glob.glob(os.path.join(logs, 'diag', 'run_*')), key=os.path.getmtime)
                   if glob.glob(os.path.join(d, '*.jpg'))]
        for folder in folders[-2:]:
            picked += sorted(glob.glob(os.path.join(folder, '*_error_*.jpg')))
        if folders:
            picked += [f for f in sorted(glob.glob(os.path.join(folders[-1], '*.jpg'))) if '_error_' not in f][-60:]
        files += [('logs/' + os.path.relpath(f, logs).replace(os.sep, '/'), f, False) for f in picked]
    return [f for f in files if f]


def single_instance(name='Local\\E7SecretShop', bring_to_front=True):
    """Chỉ cho chạy một tool: hai tool cùng điều khiển một game sẽ bấm loạn. Đã có tool đang chạy thì đưa cửa sổ của nó
    lên trước và trả về False. Giữ handle mutex tới khi thoát chương trình."""
    global _INSTANCE_MUTEX
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    _INSTANCE_MUTEX = kernel32.CreateMutexW(None, False, name)
    if ctypes.get_last_error() != 183:          # ERROR_ALREADY_EXISTS
        return True
    if not bring_to_front:
        return False
    import win32gui
    import win32process

    def bring(hwnd, _):
        if (win32gui.IsWindowVisible(hwnd) and win32gui.GetClassName(hwnd) == 'TkTopLevel'   # cửa sổ Tk: không nhầm trình duyệt
                and win32gui.GetWindowText(hwnd).startswith((TITLE, 'E7 ' + TITLE))     # bản tới 2.3: "E7 Secret Shop"
                and win32process.GetWindowThreadProcessId(hwnd)[1] != os.getpid()):
            try:
                win32gui.ShowWindow(hwnd, 9)        # SW_RESTORE
                win32gui.SetForegroundWindow(hwnd)
            except Exception:
                pass
            return False
        return True
    try:
        win32gui.EnumWindows(bring, None)
    except Exception:
        pass
    return False


_INSTANCE_MUTEX = None


def main():
    if '--selftest' in sys.argv:
        return selftest()
    if not single_instance():
        return 0
    moved = e7bot.move_old_data()           # trước migrate_data: dữ liệu của 2.3.0 mới hơn bản cạnh chương trình
    copied = e7bot.migrate_data()
    app = App(EmbeddedRoot(*sys.argv[2:4]) if sys.argv[1:2] == ['--embed'] else None)     # --embed <khung> <màu nền>
    if moved:
        app.log(t('log_moved_data', old=e7bot.OLD_DATA, path=e7bot.DATA))
    if copied:
        what = 'both' if len(copied) == 2 else 'settings' if copied == ['settings.json'] else 'logs'
        app.log(t('log_migrated_' + what, old=e7bot.LEGACY_DATA, path=e7bot.DATA))
    app.run()
    return 0


if __name__ == '__main__':
    sys.exit(main())
