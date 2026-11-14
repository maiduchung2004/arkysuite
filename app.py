"""Giao diện cho tool refresh Secret Shop - Epic Seven (Steam)."""
import ctypes
import json
import os
import queue
import re
import sys
import threading
import time
import tkinter as tk
import winsound
from tkinter import messagebox, ttk

import e7bot
import i18n
from e7bot import ITEMS, GameWindow, Limits, ShopBot, scan_once
from i18n import t
from ocr import WinOcr

SETTINGS = os.path.join(e7bot.DATA, 'settings.json')
DEFAULT_HOTKEY = 'ctrl+alt+s'

# Bảng màu của 2 màu nền (cả hai dùng giao diện 'clam' của Tk để tô màu được mọi thứ)
LIGHT = {'bg': '#f3f4f6', 'panel': '#ffffff', 'card': '#ffffff', 'hover': '#e6e8eb', 'fg': '#1f2328',
         'muted': '#5f6670', 'disabled': '#a0a6ad', 'border': '#cfd3d8', 'accent': '#1a73e8', 'accent_fg': '#ffffff',
         'accent_hover': '#1765cc', 'ok': '#188038', 'bad': '#d93025', 'warn': '#b06000'}
DARK = {'bg': '#202124', 'panel': '#303134', 'card': '#292a2d', 'hover': '#3c4043', 'fg': '#e8eaed',
        'muted': '#9aa0a6', 'disabled': '#6f7378', 'border': '#5f6368', 'accent': '#8ab4f8', 'accent_fg': '#202124',
        'accent_hover': '#aecbfa', 'ok': '#81c995', 'bad': '#f28b82', 'warn': '#fdd663'}
PALETTES = {'light': LIGHT, 'dark': DARK}
THEME_SYMBOL = {'light': '☾', 'dark': '☀'}     # nút đổi màu nền: đang Sáng -> mặt trăng, đang Tối -> mặt trời
FONT = 'Segoe UI'
# Màu chữ trong nhật ký theo loại dòng (khoá trong bảng màu)
LOG_COLORS = {'time': 'muted', 'info': 'fg', 'buy': 'accent', 'warn': 'warn', 'error': 'bad', 'done': 'ok'}
# Trạng thái lần chạy -> màu chấm trạng thái
STATUS_COLORS = {'idle': 'muted', 'scanning': 'accent', 'running': 'ok', 'pointer': 'warn', 'stopping': 'warn',
                 'done': 'ok', 'failed': 'bad'}

# Ô giới hạn chia 2 cột (chữ: 'lim_' + tên). Refresh tối đa <-> Skystone tối đa được tiêu: điền ô này thì ô kia khoá.
LIMIT_COLUMNS = [['max_refreshes', 'skystone_budget', 'max_covenant', 'max_mystic', 'max_friendship'],
                 ['max_minutes', 'gold_budget', 'skystone_reserve', 'gold_reserve']]
LIMIT_FIELDS = [key for column in LIMIT_COLUMNS for key in column]
GOLD_FIELDS = ('gold_budget', 'gold_reserve')           # nhận và hiện dạng rút gọn K / M / B
LINKED = {'max_refreshes': 'skystone_budget', 'skystone_budget': 'max_refreshes'}
UNITS = (('B', 10 ** 9), ('M', 10 ** 6), ('K', 10 ** 3))
THEMES = ['light', 'dark']
# Kích thước vùng hiển thị của game (16:9, đều >= 966px rộng nên ảnh không bị mờ)
WINDOW_SIZES = [(1280, 720), (1600, 900), (1920, 1080)]
DEFAULT_SIZE = (1280, 720)
# Thẻ số liệu bên phải: (tên, khoá chữ tiêu đề hoặc None nếu là tên riêng không dịch)
CARDS = [('time', 'card_time'), ('sky', 'card_sky'), ('covenant', None), ('mystic', None), ('friendship', None)]
CARD_NAMES = {'covenant': 'Covenant', 'mystic': 'Mystic', 'friendship': 'Friendship'}
CARD_ICONS = {'sky': 'skystone', 'covenant': 'covenant', 'mystic': 'mystic', 'friendship': 'friendship'}
UI_ICON_SIZES = (16, 20, 24, 28, 32, 40, 48)   # icon tài nguyên làm sẵn trong assets/ui (build_assets.py)
# Cột bảng lịch sử: (tên, khoá chữ tiêu đề hoặc chữ cố định, độ rộng)
HISTORY_COLUMNS = [('when', 'hist_start', 92), ('min', 'col_min', 44), ('refresh', 'Refresh', 56),
                   ('sky', 'Skystone', 62), ('gold', 'gold', 64), ('cov', 'Cov', 40), ('mys', 'Mys', 40),
                   ('fp', 'FP', 40)]

# Phím tắt dừng: tên phím của Tk -> tên phím của thư viện keyboard
TK_KEYS = {'Prior': 'page up', 'Next': 'page down', 'Scroll_Lock': 'scroll lock', 'Pause': 'pause',
           'Insert': 'insert', 'Delete': 'delete', 'Home': 'home', 'End': 'end', 'grave': '`', 'space': 'space'}
MODIFIER_KEYSYMS = {'Control_L', 'Control_R', 'Alt_L', 'Alt_R', 'Shift_L', 'Shift_R', 'Win_L', 'Win_R',
                    'Meta_L', 'Meta_R', 'Super_L', 'Super_R', 'Caps_Lock', 'Num_Lock'}
TK_MODIFIERS = (('ctrl', 0x0004), ('alt', 0x20000), ('shift', 0x0001))     # bit trong event.state của Tk trên Windows


def size_text(size):
    return f'{size[0]} × {size[1]}'


def needs_resize(cw, ch):
    """Vùng hiển thị game không đúng tỉ lệ 16:9 hoặc hẹp hơn khung chuẩn (ảnh mờ, đọc số kém)."""
    return ch <= 0 or cw < e7bot.BASE_W or abs(cw / ch - 16 / 9) > 0.01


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
    """Phím vừa nhấn (Tk) -> tên phím tắt cho thư viện keyboard ('ctrl+alt+s').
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
    Pause đứng một mình không nhận: thư viện keyboard coi Pause và Num Lock là cùng một phím."""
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


def play_sound(ok):
    try:
        winsound.PlaySound('SystemAsterisk' if ok else 'SystemExclamation', winsound.SND_ALIAS | winsound.SND_ASYNC)
    except RuntimeError:
        pass


def relaunch_as_admin():
    """Mở lại tool bằng quyền admin (Windows hỏi UAC). Trả về True nếu đã mở."""
    if getattr(sys, 'frozen', False):
        exe, params = sys.executable, None
    else:
        exe, params = sys.executable, f'"{os.path.abspath(sys.argv[0])}"'
    try:
        return ctypes.windll.shell32.ShellExecuteW(None, 'runas', exe, params, None, 1) > 32
    except Exception:
        return False


def flash_taskbar(hwnd):
    """Nhấp nháy biểu tượng trên taskbar tới khi người dùng mở cửa sổ (để biết bot đã dừng)."""
    class FLASHWINFO(ctypes.Structure):
        _fields_ = [('cbSize', ctypes.c_uint), ('hwnd', ctypes.c_void_p), ('dwFlags', ctypes.c_uint),
                    ('uCount', ctypes.c_uint), ('dwTimeout', ctypes.c_uint)]
    try:
        info = FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, 0x3 | 0xC, 0, 0)   # FLASHW_ALL | FLASHW_TIMERNOFG
        ctypes.windll.user32.FlashWindowEx(ctypes.byref(info))
    except Exception:
        pass


def dark_title_bar(widget, dark):
    """Thanh tiêu đề tối/sáng (Windows 10 2004+ / Windows 11); không hỗ trợ thì bỏ qua."""
    try:
        widget.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(widget.winfo_id())
        value = ctypes.c_int(1 if dark else 0)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
        # SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_FRAMECHANGED: vẽ lại thanh tiêu đề ngay
        ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x27)
    except Exception:
        pass


class App:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title(f'E7 Secret Shop {e7bot.VERSION} - Steam')
        self.q = queue.Queue()
        self.bot = None
        self.scanning = False
        self.closing_since = None
        self.window = GameWindow()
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
        i18n.set_language(self.settings.get('language') or i18n.detect())
        self.lang_var = tk.StringVar(value=i18n.get_language())
        self.style = ttk.Style(self.root)
        self.theme_var = tk.StringVar(value=self.settings.get('theme', 'light'))
        if self.theme_var.get() not in THEMES:
            self.theme_var.set('light')
        self._texts = []        # (widget, key, tham số, viết hoa) để đổi chữ khi đổi ngôn ngữ
        self._settings_widgets = []     # (widget, trạng thái bình thường): khoá lại khi bot đang chạy
        pos = self.settings.get('app_pos')
        if pos and self.on_screen(*pos):
            self.root.geometry(f'+{pos[0]}+{pos[1]}')

        main = ttk.Frame(self.root, padding=(14, 10, 14, 12))
        main.pack(fill='both', expand=True)

        # Tiêu đề + đổi ngôn ngữ / màu nền
        header = ttk.Frame(main)
        header.pack(fill='x', pady=(0, 8))
        ttk.Label(header, text='E7 Secret Shop', style='Title.TLabel').pack(side='left')
        ttk.Label(header, text=' · '.join([f'v{e7bot.VERSION}', 'Steam']), style='Muted.TLabel').pack(
            side='left', padx=(8, 0), pady=(5, 0))
        self.theme_btn = ttk.Button(header, width=3, style='Icon.TButton', command=self.toggle_theme)
        self.theme_btn.pack(side='right')
        self.lang_box = ttk.Combobox(header, state='readonly', width=11, values=list(i18n.LANGUAGES.values()))
        self.lang_box.current(list(i18n.LANGUAGES).index(i18n.get_language()))
        self.lang_box.bind('<<ComboboxSelected>>', lambda e: self.on_language_selected())
        self.lang_box.pack(side='right', padx=(0, 6))

        body = ttk.Frame(main)
        body.pack(fill='both', expand=True)
        left = ttk.Frame(body)
        left.grid(row=0, column=0, sticky='nw')
        ttk.Separator(body, orient='vertical').grid(row=0, column=1, sticky='ns', padx=14)
        right = ttk.Frame(body)
        right.grid(row=0, column=2, sticky='nsew')
        body.columnconfigure(2, weight=1)
        body.rowconfigure(0, weight=1)

        # ---------------- Cột trái: cài đặt
        # Cửa sổ game
        _, sec = self.section(left, 'sec_game')
        row = ttk.Frame(sec)
        row.pack(fill='x')
        self.win_label = ttk.Label(row, text='')
        self.win_label.pack(side='left')
        self._tr(ttk.Button(row, command=self.find_window), 'btn_find').pack(side='right')
        row = ttk.Frame(sec)
        row.pack(fill='x', pady=(4, 0))
        self._tr(ttk.Label(row), 'size_label').pack(side='left', padx=(0, 6))
        self.size_box = ttk.Combobox(row, state='readonly', width=11, values=[size_text(s) for s in WINDOW_SIZES])
        saved_size = tuple(self.settings.get('window_size', DEFAULT_SIZE))
        self.size_box.current(WINDOW_SIZES.index(saved_size if saved_size in WINDOW_SIZES else DEFAULT_SIZE))
        self.size_box.bind('<<ComboboxSelected>>', lambda e: self.size_box.selection_clear())
        self.size_box.pack(side='left')
        apply_btn = self._tr(ttk.Button(row, command=self.apply_window_size), 'btn_apply')
        apply_btn.pack(side='left', padx=6)
        self._settings_widgets += [(self.size_box, 'readonly'), (apply_btn, 'normal')]
        self.pin_var = tk.BooleanVar(value=self.settings.get('pin_game', False))
        self._pin_original = {}         # hwnd -> cửa sổ game có sẵn "luôn trên cùng" trước khi tool ghim không
        self._tr(ttk.Checkbutton(sec, variable=self.pin_var, command=self.apply_pin), 'pin_game').pack(
            anchor='w', pady=(4, 0))
        self.restore_var = tk.BooleanVar(value=self.settings.get('auto_restore', True))
        check = self._tr(ttk.Checkbutton(sec, variable=self.restore_var), 'auto_restore')
        check.pack(anchor='w')
        self._settings_widgets.append((check, 'normal'))

        # Vật phẩm
        _, sec = self.section(left, 'box_items')
        self.target_vars = {}
        for key, info in ITEMS.items():
            var = tk.BooleanVar(value=self.settings.get('targets', {}).get(key, True))
            check = self._tr(ttk.Checkbutton(sec, variable=var, image=self.icon(key, 18, gap=5), compound='left'),
                             'item_label', name=info['name'], price=info['price'])
            check.pack(anchor='w')
            self._settings_widgets.append((check, 'normal'))
            self.target_vars[key] = var

        # Giới hạn
        head, box = self.section(left, 'sec_limits')
        ttk.Button(head, text='?', width=2, style='Help.TButton',
                   command=self.show_limits_help).pack(side='left', padx=(6, 0))
        self._tr(ttk.Label(head, style='Muted.TLabel'), 'limits_note').pack(side='left', padx=(6, 0))
        self.limit_vars, self.limit_entries = {}, {}
        saved = self.settings.get('limits', {'skystone_budget': 300})
        box.columnconfigure(2, weight=1, minsize=16)        # khoảng trống giữa 2 cột
        for col, keys in enumerate(LIMIT_COLUMNS):
            for row_no, key in enumerate(keys):
                self._tr(ttk.Label(box), 'lim_' + key).grid(row=row_no, column=col * 3, sticky='w', padx=(0, 6),
                                                            pady=1)
                val = saved.get(key, 0)
                var = tk.StringVar(value=compact(val) if key in GOLD_FIELDS else f'{val:,}' if val else '')
                entry = ttk.Entry(box, textvariable=var, width=9, justify='right')
                entry.grid(row=row_no, column=col * 3 + 1, pady=1)
                if key in GOLD_FIELDS:
                    entry.bind('<FocusOut>', lambda e, k=key: self.shorten_gold(k))
                self._settings_widgets.append((entry, 'normal'))
                self.limit_vars[key], self.limit_entries[key] = var, entry
        self._linking = False
        self.budget_master = None           # ô đang giữ giới hạn trong cặp Refresh / Skystone
        master = self.settings.get('limit_master')
        if master not in LINKED or not self.limit_vars[master].get():
            master = next((k for k in LINKED if self.limit_vars[k].get()), None)
        if master:
            self.on_budget_changed(master)
        for key in LINKED:
            self.limit_vars[key].trace_add('write', lambda *a, k=key: self.on_budget_changed(k))

        # Tuỳ chọn
        head, sec = self.section(left, 'sec_options')
        ttk.Button(head, text='i', width=2, style='Help.TButton',
                   command=self.show_tap_help).pack(side='left', padx=(6, 0))
        self.tap_delay_var = tk.BooleanVar(value=self.settings.get('tap_delay', False))
        self.tap_offset_var = tk.BooleanVar(value=self.settings.get('tap_offset', False))
        for var, key in ((self.tap_delay_var, 'opt_tap_delay'), (self.tap_offset_var, 'opt_tap_offset')):
            check = self._tr(ttk.Checkbutton(sec, variable=var), key)
            check.pack(anchor='w')
            self._settings_widgets.append((check, 'normal'))
        self.sound_var = tk.BooleanVar(value=self.settings.get('sound', True))
        self._tr(ttk.Checkbutton(sec, variable=self.sound_var), 'opt_sound').pack(anchor='w')
        self.tracker_var = tk.BooleanVar(value=self.settings.get('tracker', True))
        self._tr(ttk.Checkbutton(sec, variable=self.tracker_var), 'opt_tracker').pack(anchor='w')
        row = ttk.Frame(sec)
        row.pack(fill='x', pady=(4, 0))
        self._tr(ttk.Label(row), 'opt_hotkey').pack(side='left', padx=(0, 6))
        hotkey = str(self.settings.get('hotkey', DEFAULT_HOTKEY))
        self.hotkey = hotkey if hotkey_ok(hotkey) else DEFAULT_HOTKEY
        self.hotkey_btn = ttk.Button(row, text=hotkey_text(self.hotkey), width=16, command=self.capture_hotkey)
        self.hotkey_btn.pack(side='left')
        self.hotkey_btn.bind('<KeyPress>', self.on_hotkey_key)
        self.hotkey_btn.bind('<FocusOut>', lambda e: self.end_hotkey_capture())
        self._settings_widgets.append((self.hotkey_btn, 'normal'))

        # Nút
        row = ttk.Frame(left)
        row.pack(fill='x', pady=(6, 0))
        self.scan_btn = self._tr(ttk.Button(row, command=self.scan), 'btn_scan')
        self.scan_btn.pack(side='left')
        self.start_btn = self._tr(ttk.Button(row, command=self.start, style='Accent.TButton'), 'btn_start')
        self.start_btn.pack(side='left', padx=6)
        self.stop_btn = self._tr(ttk.Button(row, command=self.stop, state='disabled'), 'btn_stop')
        self.stop_btn.pack(side='left')

        # ---------------- Cột phải: theo dõi lần chạy
        row = ttk.Frame(right)
        row.pack(fill='x')
        self.status_label = ttk.Label(row, text='', style='Status.TLabel')
        self.status_label.pack(side='left')
        self.compact_btn = ttk.Button(row, text='⤡', width=3, style='Icon.TButton', command=self.show_tracker)

        cards = ttk.Frame(right)
        cards.pack(fill='x', pady=(8, 0))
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
            if name in CARD_ICONS:
                ttk.Label(card, image=self.icon(CARD_ICONS[name], 24), style='CardTitle.TLabel').grid(
                    row=1, column=0, sticky='w', padx=(0, 6))
            self.card_values[name] = ttk.Label(card, text='0', style='CardValue.TLabel')
            self.card_values[name].grid(row=1, column=1 if name in CARD_ICONS else 0, sticky='w')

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
        self.log_box = tk.Text(tab, height=17, width=60, state='disabled', font=(FONT, 9), relief='flat',
                               borderwidth=0, highlightthickness=0, wrap='word', padx=6, pady=4, spacing1=1)
        scroll = ttk.Scrollbar(tab, orient='vertical', command=self.log_box.yview)
        self.log_box.config(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.log_box.pack(side='left', fill='both', expand=True)
        tab = ttk.Frame(self.tabs)
        self.tabs.add(tab)
        bottom = ttk.Frame(tab, padding=(6, 4))
        bottom.pack(side='bottom', fill='x')
        self._tr(ttk.Button(bottom, command=self.open_data_folder), 'btn_open_data').pack(side='right')
        self.history_reason = ttk.Label(bottom, text='', style='Muted.TLabel', wraplength=300, justify='left')
        self.history_reason.pack(side='left', fill='x', expand=True)
        self.history = ttk.Treeview(tab, columns=[c for c, _, _ in HISTORY_COLUMNS], show='headings', height=10,
                                    selectmode='browse')
        for name, _, width in HISTORY_COLUMNS:
            self.history.column(name, width=width, minwidth=width, anchor='w' if name == 'when' else 'e',
                                stretch=name == 'when')
        scroll = ttk.Scrollbar(tab, orient='vertical', command=self.history.yview)
        self.history.config(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.history.pack(side='left', fill='both', expand=True)
        self.history.bind('<<TreeviewSelect>>', lambda e: self.show_history_reason())

        self.change_language()
        self.apply_theme()
        self.find_window()
        if self.pin_var.get() and self.window_found:
            self.pin_game(True)
        self.setup_hotkey(self.hotkey)
        self.has_ocr = WinOcr().available
        if not self.has_ocr:
            self.log(t('warn_prefix', msg=t('no_ocr')), 'warn')
        self.load_history()
        self.root.update_idletasks()
        self.root.minsize(self.root.winfo_reqwidth(), self.root.winfo_reqheight())
        self.root.protocol('WM_DELETE_WINDOW', self.on_close)
        self.root.after(150, self.poll)

    # ------------------------------------------------------------ dựng giao diện
    def icon(self, name, size, gap=0):
        """Icon tài nguyên (assets/ui) ở cỡ làm sẵn gần nhất với `size` theo độ phóng màn hình, thêm `gap` điểm ảnh trong
        suốt bên phải (khoảng cách tới chữ). Thiếu file thì trả về '' (giao diện vẫn chạy, chỉ không có icon)."""
        key = (name, size, gap)
        if key not in self._icons:
            scale = self.root.winfo_fpixels('1i') / 96
            px = min(UI_ICON_SIZES, key=lambda n: abs(n - size * scale))
            try:
                img = tk.PhotoImage(master=self.root, file=os.path.join(e7bot.ASSETS, 'ui', f'{name}_{px}.png'))
                if gap:
                    padded = tk.PhotoImage(master=self.root, width=px + round(gap * scale), height=px)
                    padded.tk.call(padded, 'copy', img, '-to', 0, 0)
                    img = padded
            except tk.TclError:
                img = ''
            self._icons[key] = img
        return self._icons[key]

    def section(self, parent, key):
        """Một mục ở cột trái: tiêu đề chữ hoa nhỏ màu xám + khung nội dung. Trả về (hàng tiêu đề, khung)."""
        frame = ttk.Frame(parent)
        frame.pack(fill='x', pady=(0, 10))
        head = ttk.Frame(frame)
        head.pack(fill='x')
        self._tr(ttk.Label(head, style='Section.TLabel'), key, upper=True).pack(side='left')
        content = ttk.Frame(frame)
        content.pack(fill='x', pady=(3, 0))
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
        for widget, key, kw, upper in self._texts:
            text = t(key, **kw)
            widget.config(text=text.upper() if upper else text)
        self.tabs.tab(0, text=t('tab_log'))
        self.tabs.tab(1, text=t('tab_history'))
        for name, key, _ in HISTORY_COLUMNS:
            self.history.heading(name, text=t(key) if key in i18n.STRINGS else key)
        if self.capturing_hotkey:
            self.hotkey_btn.config(text=t('hotkey_press'))
        if self.tracker:
            self.tr_stop.config(text=t('btn_stop'))
        self.show_window_status()
        self.render_stats(self.last_stats)
        self.show_history_reason()

    def on_language_selected(self):
        self.lang_box.selection_clear()
        self.lang_var.set(list(i18n.LANGUAGES)[self.lang_box.current()])
        self.change_language()

    # ------------------------------------------------------------ màu nền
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
        base = (FONT, 9)
        s.configure('.', background=c['bg'], foreground=c['fg'], fieldbackground=c['panel'], bordercolor=c['border'],
                    lightcolor=c['bg'], darkcolor=c['bg'], troughcolor=c['hover'], insertcolor=c['fg'],
                    selectbackground=c['accent'], selectforeground=c['accent_fg'], focuscolor=c['bg'], font=base)
        s.map('.', foreground=[('disabled', c['disabled'])])
        s.configure('TLabel', background=c['bg'], foreground=c['fg'])
        s.configure('Muted.TLabel', foreground=c['muted'])
        s.configure('Title.TLabel', font=(FONT + ' Semibold', 14))
        s.configure('Section.TLabel', foreground=c['muted'], font=(FONT + ' Semibold', 8))
        s.configure('Status.TLabel', font=(FONT + ' Semibold', 10))
        s.configure('Card.TFrame', background=c['card'], bordercolor=c['border'], relief='solid', borderwidth=1)
        s.configure('CardTitle.TLabel', background=c['card'], foreground=c['muted'], font=(FONT, 8))
        s.configure('CardValue.TLabel', background=c['card'], foreground=c['fg'], font=(FONT + ' Semibold', 14))
        s.configure('TButton', background=c['panel'], foreground=c['fg'], bordercolor=c['border'],
                    lightcolor=c['panel'], darkcolor=c['panel'], focuscolor=c['panel'], padding=(8, 2))
        s.map('TButton', background=[('disabled', c['bg']), ('pressed', c['border']), ('active', c['hover'])],
              foreground=[('disabled', c['disabled'])], bordercolor=[('focus', c['accent'])])
        s.configure('Accent.TButton', background=c['accent'], foreground=c['accent_fg'], bordercolor=c['accent'],
                    lightcolor=c['accent'], darkcolor=c['accent'], focuscolor=c['accent'], padding=(16, 2),
                    font=(FONT + ' Semibold', 9))
        s.map('Accent.TButton', background=[('disabled', c['hover']), ('pressed', c['accent_hover']),
                                            ('active', c['accent_hover'])],
              foreground=[('disabled', c['disabled'])], bordercolor=[('disabled', c['border'])],
              lightcolor=[('disabled', c['hover'])], darkcolor=[('disabled', c['hover'])])
        s.configure('Icon.TButton', padding=(2, 0), font=('Segoe UI Symbol', 11))
        s.configure('Help.TButton', padding=0, font=(FONT, 8))
        s.configure('TEntry', fieldbackground=c['panel'], foreground=c['fg'], insertcolor=c['fg'],
                    bordercolor=c['border'], lightcolor=c['panel'], darkcolor=c['panel'], padding=(4, 1))
        s.map('TEntry', bordercolor=[('focus', c['accent'])], lightcolor=[('focus', c['accent'])],
              fieldbackground=[('disabled', c['bg'])], foreground=[('disabled', c['muted'])])
        s.configure('TCheckbutton', background=c['bg'], foreground=c['fg'], indicatorbackground=c['panel'],
                    indicatorforeground=c['accent_fg'], focuscolor=c['bg'], padding=(0, 1))
        s.map('TCheckbutton', background=[('active', c['bg'])],
              indicatorbackground=[('disabled', 'selected', c['disabled']), ('disabled', c['bg']),
                                   ('selected', c['accent']), ('active', c['hover'])])
        s.configure('TCombobox', fieldbackground=c['panel'], background=c['panel'], foreground=c['fg'],
                    arrowcolor=c['fg'], bordercolor=c['border'], lightcolor=c['panel'], darkcolor=c['panel'],
                    padding=(4, 1))
        s.map('TCombobox', fieldbackground=[('readonly', c['panel'])], foreground=[('readonly', c['fg'])],
              selectbackground=[('readonly', c['panel'])], selectforeground=[('readonly', c['fg'])],
              background=[('active', c['hover'])], bordercolor=[('focus', c['accent'])])
        s.configure('TSeparator', background=c['border'])
        s.configure('Run.Horizontal.TProgressbar', background=c['accent'], troughcolor=c['hover'],
                    bordercolor=c['hover'], lightcolor=c['accent'], darkcolor=c['accent'], thickness=6)
        s.configure('TNotebook', background=c['bg'], bordercolor=c['border'], tabmargins=(0, 0, 0, 0))
        s.configure('TNotebook.Tab', background=c['bg'], foreground=c['muted'], bordercolor=c['border'],
                    lightcolor=c['bg'], padding=(12, 3))
        s.map('TNotebook.Tab', background=[('selected', c['panel'])], foreground=[('selected', c['fg'])],
              lightcolor=[('selected', c['panel'])], expand=[('selected', (0, 0, 0, 0))])
        s.configure('Treeview', background=c['panel'], fieldbackground=c['panel'], foreground=c['fg'],
                    bordercolor=c['panel'], lightcolor=c['panel'], darkcolor=c['panel'], rowheight=20)
        s.map('Treeview', background=[('selected', c['accent'])], foreground=[('selected', c['accent_fg'])])
        s.configure('Treeview.Heading', background=c['bg'], foreground=c['muted'], bordercolor=c['border'],
                    lightcolor=c['bg'], darkcolor=c['bg'], relief='flat', font=(FONT, 8))
        s.map('Treeview.Heading', background=[('active', c['hover'])])
        s.configure('TScrollbar', background=c['panel'], troughcolor=c['panel'], bordercolor=c['panel'],
                    lightcolor=c['panel'], darkcolor=c['panel'], arrowcolor=c['muted'], gripcount=0)
        s.map('TScrollbar', background=[('active', c['hover'])])
        self.root.configure(bg=c['bg'])
        self.log_box.config(bg=c['panel'], fg=c['fg'], insertbackground=c['fg'],
                            selectbackground=c['accent'], selectforeground=c['accent_fg'])
        for tag, key in LOG_COLORS.items():
            self.log_box.tag_configure(tag, foreground=c[key])
        # danh sách thả xuống của các ô chọn (Listbox riêng của Tk, không theo ttk.Style)
        for box in (self.size_box, self.lang_box):
            listbox = f'{box.tk.call("ttk::combobox::PopdownWindow", box)}.f.l'
            box.tk.call(listbox, 'configure', '-background', c['panel'], '-foreground', c['fg'],
                        '-selectbackground', c['accent'], '-selectforeground', c['accent_fg'])
        self.theme_btn.config(text=THEME_SYMBOL[self.theme_var.get()])
        self.show_window_status()
        self.render_status()
        dark = self.theme_var.get() == 'dark'
        dark_title_bar(self.root, dark)
        if self.tracker:
            self.tracker.configure(bg=c['bg'])
            dark_title_bar(self.tracker, dark)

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
        kèm cảnh báo. Trả về False nếu không chạy được."""
        import win32gui
        if self.window.minimized():
            if not self.restore_var.get():
                return True                 # đã tắt "tự mở lại": bot chờ người dùng mở lại như trước
            self.window.restore_no_focus()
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
                return json.load(f)
        except Exception:
            return {}

    def save_settings(self):
        # Đang hiện thanh theo dõi thì cửa sổ chính bị ẩn: lấy vị trí đã ghi lúc ẩn
        pos = self.tracker_pos if self.tracker else [self.root.winfo_x(), self.root.winfo_y()]
        data = {
            'targets': {k: v.get() for k, v in self.target_vars.items()},
            'limits': {k: parse_int(v.get()) or 0 for k, v in self.limit_vars.items()},
            'auto_restore': self.restore_var.get(),
            'theme': self.theme_var.get(),
            'language': self.lang_var.get(),
            'window_size': list(WINDOW_SIZES[self.size_box.current()]),
            'app_pos': pos,
            'pin_game': self.pin_var.get(),
            'limit_master': self.budget_master,
            'tap_delay': self.tap_delay_var.get(),
            'tap_offset': self.tap_offset_var.get(),
            'sound': self.sound_var.get(),
            'tracker': self.tracker_var.get(),
            'hotkey': self.hotkey,
        }
        try:
            os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
            with open(SETTINGS, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    # ------------------------------------------------------------ phím tắt dừng
    def setup_hotkey(self, name):
        """Đăng ký phím tắt dừng toàn hệ thống (bỏ phím cũ chỉ khi phím mới đăng ký được). True nếu được."""
        try:
            import keyboard
            handle = keyboard.add_hotkey(name, lambda: self.q.put(('hotkey', None)))
            if self.hotkey_handle is not None:
                try:
                    keyboard.remove_hotkey(self.hotkey_handle)
                except (KeyError, ValueError):
                    pass
            self.hotkey_handle = handle
            return True
        except Exception as e:
            self.log(t('log_hotkey_fail', e=e), 'warn')
            return False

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
            self.log(t('hotkey_set', hotkey=hotkey_text(name)))
        self.end_hotkey_capture()
        return 'break'

    # ------------------------------------------------------------ hành động
    def find_window(self):
        self.window_found = self.window.find()
        if self.window_found:
            import win32gui
            _, _, w, h = win32gui.GetClientRect(self.window.hwnd)
            self.window_size = (w, h)
        self.show_window_status()
        return self.window_found

    def show_window_status(self):
        if self.window_found and self.window.minimized():
            text = t('win_found_min')
        elif self.window_found:
            text = t('win_found', w=self.window_size[0], h=self.window_size[1])
        else:
            text = t('win_not_found')
        c = self.palette()
        self.win_label.config(text='● ' + text, foreground=c['ok'] if self.window_found else c['bad'])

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
        if not self.window.alive() and not self.find_window():
            messagebox.showerror(t('title_error'), t('err_no_window'))
            return
        if not self.check_admin() or not self.ensure_game_size():
            return
        self.scanning = True
        self.state_before_scan = self.run_state
        self.run_state = 'scanning'
        self.render_status()
        self.scan_btn.config(state='disabled')
        self.start_btn.config(state='disabled')
        self.log(t('log_scanning'))

        def work():
            try:
                result = scan_once(self.window)
            except Exception as e:
                result = t('scan_error', e=repr(e))
            self.q.put(('scan_done', result))

        threading.Thread(target=work, daemon=True).start()

    def start(self):
        if self.bot or self.scanning:
            return
        if not self.window.alive() and not self.find_window():
            messagebox.showerror(t('title_error'), t('err_no_window'))
            return
        values = {k: parse_int(v.get()) for k, v in self.limit_vars.items()}
        bad = [t('lim_' + k) for k in LIMIT_FIELDS if values[k] is None]
        if bad:
            messagebox.showerror(t('title_bad_limits'), t('msg_bad_limits') + '\n- ' + '\n- '.join(bad))
            return
        limits = Limits(**values)
        targets = {k: v.get() for k, v in self.target_vars.items()}
        if not any(targets.values()):
            messagebox.showerror(t('title_error'), t('err_no_targets'))
            return
        if not (limits.skystone_budget or limits.skystone_reserve or limits.max_refreshes or limits.max_minutes):
            if not messagebox.askyesno(t('title_no_limit'), t('msg_no_limit')):
                return
        if not self.has_ocr and not messagebox.askyesno(t('title_no_ocr'), t('no_ocr') + '\n\n' + t('msg_run_anyway')):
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
        self.start_btn.config(state='disabled')
        self.scan_btn.config(state='disabled')
        self.stop_btn.config(state='normal')
        self.lock_settings(True)
        if self.pin_var.get():
            self.pin_game(True)                 # game mở lại sau khi tool ghim thì cửa sổ mới chưa được ghim
        self.bot.start()
        self.render_stats(self.bot.stats)
        self.compact_btn.pack(side='right')
        if self.tracker_var.get():
            self.show_tracker()

    def lock_settings(self, locked):
        """Khoá các ô cài đặt khi bot đang chạy (bot đã đọc cài đặt lúc bấm Bắt đầu, sửa giữa chừng không có tác dụng)."""
        for widget, normal in self._settings_widgets:
            widget.config(state='disabled' if locked else normal)
        if not locked and self.budget_master:
            self.limit_entries[LINKED[self.budget_master]].config(state='disabled')

    # ------------------------------------------------------------ ô giới hạn
    def on_budget_changed(self, source):
        """Refresh tối đa <-> Skystone tối đa được tiêu (mỗi refresh 3 Skystone): điền một ô thì ô kia khoá lại
        và hiện con số tương ứng; xoá trống thì cả hai mở lại."""
        if self._linking:
            return
        other = LINKED[source]
        text = self.limit_vars[source].get().strip()
        self._linking = True
        try:
            if text:
                n = parse_int(text)
                cost = e7bot.REFRESH_COST
                derived = None if n is None else n * cost if source == 'max_refreshes' else n // cost
                self.limit_vars[other].set(f'{derived:,}' if derived else '')
                self.limit_entries[other].config(state='disabled')
                self.budget_master = source
            elif self.budget_master == source:
                self.limit_vars[other].set('')
                self.limit_entries[other].config(state='disabled' if self.bot else 'normal')
                self.budget_master = None
        finally:
            self._linking = False

    def shorten_gold(self, key):
        """Rời ô vàng: viết lại dạng rút gọn (1500000 -> 1.5M). Nhập sai thì để nguyên cho người dùng sửa."""
        n = parse_int(self.limit_vars[key].get())
        if n is not None:
            self.limit_vars[key].set(compact(n))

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
        if self.tracker:
            self.tr_stop.config(state='disabled')
        self.run_state = 'stopping'
        self.render_status()

    def on_close(self):
        """Đang chạy thì yêu cầu dừng và chờ bot hoàn tất thao tác dở dang + ghi lịch sử rồi mới đóng."""
        self.save_settings()
        if self.bot and self.bot.thread and self.bot.thread.is_alive():
            if self.closing_since is None:
                self.closing_since = time.time()
                self.bot.stop()
                self.log(t('log_closing'))
            if time.time() - self.closing_since < 30:
                self.root.after(200, self.on_close)
                return
        if self.window.alive():
            self.pin_game(False)                # đóng tool: trả cửa sổ game về trạng thái trước khi ghim
        self.root.destroy()

    def apply_pin(self):
        if not self.window.alive() and not self.find_window():
            return
        if not self.pin_game(self.pin_var.get()):
            self.log(t('pin_fail'), 'warn')

    def pin_game(self, on):
        """Ghim cửa sổ game; bỏ ghim = trả về đúng trạng thái trước khi tool ghim lần đầu."""
        hwnd = self.window.hwnd
        if on:
            self._pin_original.setdefault(hwnd, self.window.is_topmost())
            return self.window.set_topmost(True)
        if hwnd not in self._pin_original:
            return True                         # tool chưa từng ghim cửa sổ này: không đụng tới
        return self.window.set_topmost(self._pin_original.pop(hwnd))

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
        tr.title('E7 Secret Shop')
        tr.resizable(False, False)
        tr.attributes('-topmost', True)
        tr.attributes('-toolwindow', True)
        frame = ttk.Frame(tr, padding=(10, 6))
        frame.pack(fill='both', expand=True)
        self.tr_status = ttk.Label(frame, text='', style='Status.TLabel')
        self.tr_status.pack(side='left', padx=(0, 6))
        self.tr_items = {}
        for key in list(ITEMS) + ['skystone']:
            self.tr_items[key] = ttk.Label(frame, image=self.icon(key, 16, gap=3), compound='left')
            self.tr_items[key].pack(side='left', padx=(6, 0))
        self.tr_eta = ttk.Label(frame, text='', style='Muted.TLabel')
        self.tr_eta.pack(side='left', padx=(10, 10))
        ttk.Button(frame, text='⤢', width=3, style='Icon.TButton', command=self.hide_tracker).pack(side='right')
        self.tr_stop = ttk.Button(frame, text=t('btn_stop'), command=self.stop)
        self.tr_stop.pack(side='right', padx=(0, 6))
        tr.protocol('WM_DELETE_WINDOW', self.hide_tracker)
        tr.geometry(f'+{self.root.winfo_x()}+{self.root.winfo_y()}')
        self.tracker = tr
        tr.configure(bg=self.palette()['bg'])
        dark_title_bar(tr, self.theme_var.get() == 'dark')
        self.root.withdraw()
        self.render_stats(self.last_stats)

    def hide_tracker(self):
        """Đóng thanh theo dõi, hiện lại cửa sổ chính (bot vẫn chạy nếu chưa dừng)."""
        if not self.tracker:
            return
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
                elif kind == 'finish':
                    self.finish()
        except queue.Empty:
            pass
        if self.bot:
            self.render_stats(self.bot.stats)

    def finish(self):
        stats, failed = self.bot.stats, self.bot.failed
        self.bot = None
        self.run_state = 'failed' if failed else 'done'
        self.render_stats(stats)                # bot đã dừng: không còn hiện "còn ~..."
        self.start_btn.config(state='normal')
        self.scan_btn.config(state='normal')
        self.stop_btn.config(state='disabled')
        self.lock_settings(False)
        self.compact_btn.pack_forget()
        self.hide_tracker()
        self.render_status()
        self.load_history()
        if self.sound_var.get():
            play_sound(not failed)
        flash_taskbar(ctypes.windll.user32.GetParent(self.root.winfo_id()))

    def render_status(self):
        state = self.run_state
        if state == 'running' and self.last_stats is not None and self.last_stats.status == 'pointer':
            state = 'pointer'
        c = self.palette()
        self.status_label.config(text='● ' + t('status_' + state), foreground=c[STATUS_COLORS[state]])
        if self.tracker:
            self.tr_status.config(text='● ' + t('status_' + state), foreground=c[STATUS_COLORS[state]])

    def render_stats(self, s):
        self.last_stats = s
        self.render_status()
        if s is None:
            for label in self.card_values.values():
                label.config(text='0')
            self.card_values['time'].config(text='00:00')
            self.progress.config(value=0)
            self.progress_label.config(text=t('prog_idle'))
            self.now_frame.pack_forget()
            return
        L = self.run_limits
        sky_cap = L.skystone_budget or L.max_refreshes * e7bot.REFRESH_COST
        self.card_values['time'].config(text=clock(s.elapsed()))
        self.card_values['sky'].config(text=f'{s.skystone_spent:,}' + (f' / {sky_cap:,}' if sky_cap else ''))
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
            self.tr_eta.config(text=t('prog_eta', eta=duration(eta)) if eta is not None else '')

    def load_history(self):
        self.history.delete(*self.history.get_children())
        self.history_reasons = {}
        for row in e7bot.read_history():
            when, minutes, refresh, sky, gold, cov, mys, fp, reason = row
            try:
                gold = compact(int(gold)) or '0'
            except ValueError:
                pass
            iid = self.history.insert('', 'end', values=(when[5:16], minutes, refresh, sky, gold, cov, mys, fp))
            self.history_reasons[iid] = reason
        self.show_history_reason()

    def show_history_reason(self):
        selected = self.history.selection()
        if selected:
            text = self.history_reasons.get(selected[0], '')
        else:
            text = t('hist_pick') if self.history_reasons else t('hist_empty')
        self.history_reason.config(text=text)

    def log(self, msg, level='info'):
        """Thêm một dòng vào nhật ký: giờ màu xám, nội dung tô màu theo loại (mua / cảnh báo / lỗi / xong)."""
        m = re.match(r'\[(\d\d:\d\d:\d\d)\] ', msg)
        stamp, text = (m.group(1), msg[m.end():]) if m else (time.strftime('%H:%M:%S'), msg)
        self.log_box.config(state='normal')
        self.log_box.insert('end', stamp + '  ', 'time')
        self.log_box.insert('end', text + '\n', level if level in LOG_COLORS else 'info')
        self.log_box.see('end')
        self.log_box.config(state='disabled')

    def run(self):
        self.root.after(300, self.check_admin)
        self.root.mainloop()


def selftest():
    """--selftest: kiểm tra bản cài (ảnh mẫu, OCR, cửa sổ game; chỉ chụp màn hình, không bấm gì),
    ghi kết quả ra selftest.txt trong thư mục dữ liệu. Trả về mã thoát 0 nếu ảnh mẫu tải được."""
    lines = [f'E7 Secret Shop {e7bot.VERSION}', f'frozen={getattr(sys, "frozen", False)} code={e7bot.ROOT} '
             f'data={e7bot.DATA}']
    vision = None
    try:
        vision = e7bot.Vision()
        lines.append(f'assets: OK ({len(vision.numbers.Y)} digit samples)')
    except Exception as e:
        lines.append(f'assets: ERROR {e!r}')
    ocr = WinOcr()
    lines.append(f'windows OCR: {ocr.language if ocr.available else "NOT AVAILABLE"}')
    lines.append(f'tool elevated: {e7bot.self_elevated()}')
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


def main():
    if '--selftest' in sys.argv:
        return selftest()
    copied = e7bot.migrate_data()
    app = App()
    if copied:
        what = 'both' if len(copied) == 2 else 'settings' if copied == ['settings.json'] else 'logs'
        app.log(t('log_migrated_' + what, old=e7bot.LEGACY_DATA, path=e7bot.DATA))
    app.run()
    return 0


if __name__ == '__main__':
    sys.exit(main())
