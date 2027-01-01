"""Each tool runs in its own process and venv and draws into a frame of this window (hub_link.py).
Standard library only."""
import ctypes
import faulthandler
import json
import os
import queue
import runpy
import subprocess
import sys
import threading
import time
import tkinter as tk
import traceback
import webbrowser
from ctypes import wintypes

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(HERE, 'shared'))
from hub_link import (ADMIN_TEXTS, MENU_W, TOOL_SIZE, VERSION, WINDOW_SIZE, apply_ui_scale, keep_awake,  # noqa: E402
                      keep_ui_scale, relaunch_as_admin, release_instances, single_instance, use_logo)
from lang import Lang, detect as detect_language    # noqa: E402
from tray import Tray, reopen                       # noqa: E402
import error_reports                                # noqa: E402
import message_box as messagebox                   # noqa: E402
import notices                                      # noqa: E402
import opt_in                                       # noqa: E402
import report                                       # noqa: E402
import support                                      # noqa: E402
import usage_stats                                  # noqa: E402
from flat_menu import FlatMenu                      # noqa: E402
from notice_window import NoticeWindow              # noqa: E402
from report import log_tail, mix, version_tuple         # noqa: E402
from rounded import BOX_RADIUS, CONTROL_RADIUS, RoundButton, rounded_image  # noqa: E402

TITLE = 'Arkysuite'
FROZEN = getattr(sys, 'frozen', False)
DATA = os.path.join(os.environ['LOCALAPPDATA'], TITLE) if FROZEN else HERE
SETTINGS = os.path.join(DATA, 'settings.json')
LOGS = os.path.join(DATA, 'logs')
HUB_LOG_MAX = 200_000
MAX_WARM_TOOLS = 2
IDLE_EVICT_SEC = 180
SCRIPTS = ('secret-shop/app.py', 'auto-repeat-battle/app.py', 'draft-helper/app.py', 'gear-check/app.py', 'idle-forge/app.py',
           'auto-labyrinth/app.py', 'auto-arena/app.py', 'draft-helper/art.py', 'draft-helper/stove.py', 'draft-helper/train.py')
FONT = 'Segoe UI'
TOOLS = [('secret-shop', 'Secret Shop', os.path.join(HERE, 'secret-shop'), os.path.join(HERE, 'assets', 'shop_{}.png')),
         ('auto-repeat-battle', 'Auto Repeat Battle', os.path.join(HERE, 'auto-repeat-battle'), os.path.join(HERE, 'assets', 'repeat_{}.png')),
         ('draft-helper', 'Draft Helper', os.path.join(HERE, 'draft-helper'), os.path.join(HERE, 'assets', 'draft_{}.png')),
         ('gear-check', 'Gear Check', os.path.join(HERE, 'gear-check'), os.path.join(HERE, 'assets', 'gear_{}.png')),
         ('idle-forge', "Artena's Idle Forge", os.path.join(HERE, 'idle-forge'), os.path.join(HERE, 'assets', 'forge_{}.png')),
         ('auto-labyrinth', 'Auto Labyrinth', os.path.join(HERE, 'auto-labyrinth'), os.path.join(HERE, 'assets', 'labyrinth_{}.png')),
         ('auto-arena', 'Auto Arena', os.path.join(HERE, 'auto-arena'), os.path.join(HERE, 'assets', 'arena_{}.png'))]
CLICKERS = ('secret-shop', 'auto-repeat-battle', 'idle-forge', 'auto-labyrinth', 'auto-arena')
IN_DEVELOPMENT = ('auto-labyrinth',)
SYNCED = {'sound': None,
          'pin_game': ('secret-shop', 'auto-repeat-battle', 'idle-forge', 'auto-labyrinth'),
          'topmost': ('draft-helper', 'gear-check')}
LANGUAGES = {'en': 'English', 'vi': 'Tiếng Việt'}
WINDOW_SIZES = {f'{w}x{h}': (w, h) for w, h in ((960, 540), WINDOW_SIZE, (1600, 900), (1920, 1080), (2560, 1440))}
FOLLOW_WINDOWS = 'windows'
STRINGS = {
    'not_open': {'en': 'Not open', 'vi': 'Chưa mở'},
    'in_development': {'en': 'Work in progress', 'vi': 'Đang phát triển'},
    'starting': {'en': 'Starting', 'vi': 'Đang mở'},
    'stopped': {'en': 'Stopped', 'vi': 'Đã dừng'},
    'starting_name': {'en': 'Starting {name}...', 'vi': 'Đang mở {name}...'},
    'btn_start': {'en': 'Start', 'vi': 'Bắt đầu'},
    'btn_accept': {'en': 'I understand', 'vi': 'Tôi đã hiểu'},
    'btn_cancel': {'en': 'Cancel', 'vi': 'Huỷ'},
    'btn_report_this': {'en': 'Report this problem', 'vi': 'Báo lỗi này'},
    'warning': {'en': '{name} clicks inside the game for you.\n\n'
                      'This may break the Terms of Service of the game.\n'
                      'Your account may be suspended or permanently banned.\n\n'
                      'Use it at your own risk.',
                'vi': '{name} tự bấm trong game thay bạn.\n\n'
                      'Việc này có thể vi phạm Điều khoản dịch vụ của game.\n'
                      'Tài khoản của bạn có thể bị khoá tạm thời hoặc vĩnh viễn.\n\n'
                      'Bạn tự chịu rủi ro khi dùng.'},
    'not_set_up': {'en': '{name} is not set up yet.\nRun run.bat in this folder once, then close it and press Start:\n{folder}',
                   'vi': '{name} chưa được cài.\nChạy run.bat trong thư mục này một lần, đóng nó rồi bấm Bắt đầu:\n{folder}'},
    'not_opened': {'en': '{name} was not opened.\nChoose another tool on the left, or press Start to read the warning again.',
                   'vi': 'Chưa mở {name}.\nChọn tool khác ở bên trái, hoặc bấm Bắt đầu để đọc lại cảnh báo.'},
    'error': {'en': '{name} stopped because of an error.', 'vi': '{name} đã dừng vì gặp lỗi.'},
    'closed': {'en': '{name} has closed.', 'vi': 'Đã đóng {name}.'},
    'own_window': {'en': '{name} is already open in its own window.\nClose that window, then press Start.',
                   'vi': '{name} đang mở ở cửa sổ riêng.\nĐóng cửa sổ đó rồi bấm Bắt đầu.'},
    'still_finishing': {'en': '{name} is still finishing its work. Close it now anyway?',
                        'vi': '{name} đang làm nốt việc dở. Vẫn đóng ngay?'},
    'news': {'en': 'Version {version} is out!', 'vi': 'Đã có bản {version}!'},
    'download': {'en': 'Download', 'vi': 'Tải về'},
    'menu_check': {'en': 'Check for updates', 'vi': 'Kiểm tra bản cập nhật'},
    'checking': {'en': 'Checking for updates…', 'vi': 'Đang kiểm tra…'},
    'up_to_date': {'en': 'You have the latest version ({version})', 'vi': 'Bạn đang dùng bản mới nhất ({version})'},
    'check_failed': {'en': 'Could not check for updates. Check your internet connection or try again later.\n\n'
                           'Open the download page instead?',
                     'vi': 'Không kiểm tra được bản mới. Hãy xem lại kết nối mạng hoặc thử lại sau.\n\nMở trang tải về?'},
    'menu_updates': {'en': 'Show news', 'vi': 'Báo tin mới'},
    'menu_usage_stats': {'en': 'Share usage statistics', 'vi': 'Gửi thống kê sử dụng'},
    'menu_error_reports': {'en': 'Send errors automatically', 'vi': 'Gửi lỗi tự động'},
    'menu_window_size': {'en': 'Window size', 'vi': 'Cỡ cửa sổ'},
    'follow_windows': {'en': 'Follow Windows', 'vi': 'Theo Windows'},
    'size_restart': {'en': 'Arkysuite will close and open again at the new size.\nOpen tools will close too.',
                     'vi': 'Arkysuite sẽ đóng rồi tự mở lại với cỡ mới.\nCác tool đang mở cũng sẽ đóng.'},
    'size_small_text': {'en': 'Text is small and harder to read at this size.', 'vi': 'Ở cỡ này chữ nhỏ và khó đọc hơn.'},
    'size_busy': {'en': 'Stop the running tool and close the other Arkysuite windows, then choose the size again.',
                  'vi': 'Hãy dừng tool đang chạy và đóng các cửa sổ Arkysuite khác, rồi chọn lại cỡ cửa sổ.'},
    'menu_language': {'en': 'Language', 'vi': 'Ngôn ngữ'},
    'menu_close_tray': {'en': 'Close to notification area', 'vi': 'Đóng xuống khay hệ thống'},
    'menu_restore': {'en': 'Open Arkysuite', 'vi': 'Mở Arkysuite'},
    'menu_exit': {'en': 'Exit Arkysuite', 'vi': 'Thoát Arkysuite'},
    'tray_failed': {'en': 'Windows could not show the Arkysuite tray icon.',
                    'vi': 'Windows không hiện được biểu tượng Arkysuite trong khay hệ thống.'},
    'run_finished': {'en': 'Run finished', 'vi': 'Đã chạy xong'},
    'run_stopped_check': {'en': 'Stopped: please check', 'vi': 'Đã dừng: cần xem lại'},
}
_text = Lang(STRINGS, LANGUAGES)
t = _text.t
ICON_SIZES, ARKY_SIZES = (21, 28, 32, 40, 48), (108, 144, 180, 216, 288)
LATEST_API = support.REPO_URL.replace('https://github.com/', 'https://api.github.com/repos/') + '/releases/latest'
RELEASES = report.RELEASES_URL
CHECK_EVERY = 24 * 3600
NOTICE_TICK = 30
MANUAL_ANSWER_MS = 8000
BUBBLE, BUBBLE_TAIL = (164, 82), 10
from theme import HUB_PALETTES as PALETTES
user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
user32.SetClassLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
user32.SetClassLongPtrW.restype = gdi32.CreateSolidBrush.restype = ctypes.c_void_p
gdi32.DeleteObject.argtypes = [ctypes.c_void_p]


def fetch_latest():
    """Returns None if GitHub cannot be asked. Runs on a worker thread."""
    import urllib.request
    req = urllib.request.Request(LATEST_API, headers={'User-Agent': f'{TITLE}/{VERSION}', 'Accept': 'application/vnd.github+json'})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            tag = json.load(r).get('tag_name')
    except (OSError, ValueError, AttributeError) as e:
        log_error(f'update check failed: {type(e).__name__}: {e}')
        return None
    return tag if version_tuple(tag) else None


def load_settings(path=SETTINGS):
    new = not os.path.exists(path)
    try:
        with open(path, encoding='utf-8') as f:
            got = json.load(f)
    except (OSError, ValueError):
        got = {}
    got = got if isinstance(got, dict) else {}
    pairs = {k: got.get(k) for k in ('pos', 'size')}
    accepted = got.get('accepted') if isinstance(got.get('accepted'), list) else []
    good = {k: v for k, v in pairs.items() if isinstance(v, list) and len(v) == 2 and all(type(n) is int for n in v)}
    return {'theme': got.get('theme') if got.get('theme') in ('light', 'dark') else 'dark',
            'language': got.get('language') if got.get('language') in LANGUAGES else detect_language(),
            'tool': got.get('tool') if got.get('tool') in [t[0] for t in TOOLS] else TOOLS[0][0],
            'pos': good.get('pos'), 'size': good.get('size') or [640, 560],
            'window_size': got.get('window_size') if got.get('window_size') in (FOLLOW_WINDOWS, *WINDOW_SIZES)
            else '{}x{}'.format(*WINDOW_SIZE) if new else FOLLOW_WINDOWS,
            'accepted': [k for k in CLICKERS if k in accepted],
            'updates': got.get('updates') if isinstance(got.get('updates'), bool) else True,
            **{k: got.get(k) if isinstance(got.get(k), bool) else None for k in SYNCED},
            'close_to_tray': got.get('close_to_tray') is True,
            'ask_sending': got.get('ask_sending') is True,
            'checked': got.get('checked') if type(got.get('checked')) is int else 0,
            'latest': got.get('latest') if version_tuple(got.get('latest')) else None,
            'dismissed': got.get('dismissed') if version_tuple(got.get('dismissed')) else None,
            'notices': notices.parse_list(got.get('notices')),
            'notices_checked': got.get('notices_checked') if type(got.get('notices_checked')) is int else 0,
            'notices_failed': got.get('notices_failed') is True,
            'notices_hidden': notices.parse_hidden(got.get('notices_hidden'))}


def log_error(text):
    path = os.path.join(LOGS, 'hub.log')
    try:
        os.makedirs(LOGS, exist_ok=True)
        with open(path, 'a', encoding='utf-8', errors='replace') as f:
            f.write(f'{time.strftime("%Y-%m-%d %H:%M:%S")} Arkysuite {VERSION}\n{text.rstrip()}\n\n')
        if os.path.getsize(path) > HUB_LOG_MAX:
            with open(path, 'rb') as f:
                f.seek(-(HUB_LOG_MAX // 2), 2)
                keep = f.read()
            with open(path, 'wb') as f:
                f.write(keep[keep.find(b'\n') + 1:])
    except OSError:
        pass


def work_area(x, y):
    user32.MonitorFromPoint.restype = ctypes.c_void_p
    return monitor_work(user32.MonitorFromPoint(wintypes.POINT(x, y), 0))


def monitor_work(monitor):
    class Info(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('full', wintypes.RECT), ('work', wintypes.RECT), ('flags', wintypes.DWORD)]
    info = Info(ctypes.sizeof(Info))
    if not monitor or not user32.GetMonitorInfoW(ctypes.c_void_p(monitor), ctypes.byref(info)):
        return None
    return info.work.left, info.work.top, info.work.right, info.work.bottom


def window_room(pos):
    """(width, height) in pixels left for the content of a window at `pos`, on its monitor or else on the main one."""
    user32.MonitorFromPoint.restype = ctypes.c_void_p
    # The invisible frame of a window at the edge of a monitor starts on the monitor beside it.
    monitor = user32.MonitorFromPoint(wintypes.POINT(pos[0] + 60, pos[1] + 15) if pos else wintypes.POINT(0, 0), 1)
    area, dpi = monitor_work(monitor) or (0, 0, 0, 0), [wintypes.UINT(96), wintypes.UINT(96)]
    try:
        ctypes.windll.shcore.GetDpiForMonitor(ctypes.c_void_p(monitor), 0, *map(ctypes.byref, dpi))
        title, frame, padding = (user32.GetSystemMetricsForDpi(part, dpi[0].value) for part in (4, 33, 92))
    except (OSError, AttributeError):
        title, frame, padding = (user32.GetSystemMetrics(part) for part in (4, 33, 92))
    return area[2] - area[0] - 2 * (frame + padding), area[3] - area[1] - title - frame - padding


def sizes_that_fit(room):
    """1280x720 and smaller are always offered."""
    return [key for key, (w, h) in WINDOW_SIZES.items() if w <= WINDOW_SIZE[0] or (w <= room[0] and h <= room[1])]


def scale_for(choice, room):
    """Zoom of the whole window, 0 = the Windows display scale. A size too large for the monitor becomes the largest that fits."""
    if choice == FOLLOW_WINDOWS:
        return 0
    return min(WINDOW_SIZES[choice][0], max(WINDOW_SIZES[key][0] for key in sizes_that_fit(room))) / WINDOW_SIZE[0]


class Page:
    def __init__(self, hub, key, name, folder, icon):
        self.hub, self.key, self.name, self.folder = hub, key, name, folder
        self.proc, self.frame, self.state, self.note = None, None, {}, 'not_open'
        self.code = None
        self.text = ('', {})
        self.hovered = False
        self.last_used = 0.0
        self.evicting = False
        self.row = tk.Frame(hub.menu, cursor='hand2')
        self.row.pack(fill='x')
        self.mark = tk.Frame(self.row, width=hub.px(3))
        self.mark.pack(side='left', fill='y')
        dark = hub.load_icon(icon)
        self.icons = {'dark': dark, 'light': hub.load_icon(icon.replace('_{}', '_light_{}')) or dark}
        self.image = tk.Label(self.row, image=self.icons[hub.cfg['theme']], bd=0, width=hub.px(34))
        self.image.pack(side='left', padx=hub.px(6), pady=hub.px(5))
        box = tk.Frame(self.row)
        box.pack(side='left', fill='x', expand=True, padx=(0, hub.px(10)))
        self.title = tk.Label(box, text=name, font=(FONT + ' Semibold', 10), anchor='w', bd=0, pady=0)
        self.title.pack(fill='x')
        self.label = tk.Label(box, font=(FONT, 9), anchor='w', justify='left', bd=0, pady=0,
                              wraplength=hub.px(MENU_W - 59))
        self.label.pack(fill='x')
        self.parts = (self.row, self.image, box, self.title, self.label)
        for w in (*self.parts, self.mark):
            w.bind('<Button-1>', lambda e: hub.select(self))
            w.bind('<Enter>', self._on_enter)
            w.bind('<Leave>', self._on_leave)

    def _on_enter(self, _event=None):
        if not self.hovered:
            self.hovered = True
            self.paint()

    def _on_leave(self, event):
        w = self.row.winfo_containing(event.x_root, event.y_root)
        if w is not None and (w is self.row or str(w).startswith(str(self.row) + '.')):
            return
        if self.hovered:
            self.hovered = False
            self.paint()

    @property
    def ready(self):
        return self.proc is not None and bool(self.state.get('ready'))

    @property
    def failed(self):
        return self.proc is None and self.text[0] == 'error'

    def paint(self, hover=None):
        c, here = self.hub.colors, self.hub.page is self
        hover = self.hovered if hover is None else hover
        back = c['bg'] if here else c['hover'] if hover else c['menu']
        for w in self.parts:
            w.configure(bg=back)
        self.mark.configure(bg=c['gold'] if here else back)
        self.image.configure(image=self.icons[self.hub.cfg['theme']])
        self.title.configure(fg=c['fg'])
        in_development = self.note == 'not_open' and self.key in IN_DEVELOPMENT
        idle = ('warn', t('in_development')) if in_development else ('muted', t(self.note))
        color, text = self.state.get('status') or idle
        self.label.configure(text=text, fg=c.get(color, c['muted']))

    def start(self):
        python = [sys.executable, '--run'] if FROZEN else [os.path.join(self.folder, '.venv', 'Scripts', 'pythonw.exe')]
        if not FROZEN and not os.path.exists(os.path.join(self.folder, '.venv', 'installed.ok')):
            return self.ended('not_set_up', folder=self.folder)
        self.state, self.note = {}, 'starting'
        self.evicting = False
        self.last_used = time.monotonic()
        self.frame = tk.Frame(self.hub.content, container=True)
        os.makedirs(LOGS, exist_ok=True)
        path = os.path.join(LOGS, self.key + '.log')
        try:
            os.replace(path, os.path.join(LOGS, self.key + '.prev.log'))
        except OSError:
            pass
        env = {**os.environ, 'ARKYSUITE_LANGUAGE': self.hub.cfg['language'], 'ARKYSUITE_HUB_THEME_SYNC': '1'}
        env.pop('ARKYSUITE_UI_SCALE', None)
        if self.hub.root.ui_scale:
            env['ARKYSUITE_UI_SCALE'] = str(self.hub.root.ui_scale)
        for key in SYNCED:
            name, value = 'ARKYSUITE_' + key.upper(), self.hub.cfg[key]
            env.pop(name, None)
            if value is not None:
                env[name] = '1' if value else '0'
        if not FROZEN:
            env['PYTHONIOENCODING'] = 'utf-8:backslashreplace'
        with open(path, 'w', encoding='utf-8') as log:
            self.proc = subprocess.Popen([*python, *self.command(), '--embed', str(self.frame.winfo_id()), self.hub.cfg['theme']],
                                         cwd=self.folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, env=env)
        threading.Thread(target=self.listen, args=(self.proc,), daemon=True).start()

    def command(self):
        return [self.key + '/app.py' if FROZEN else 'app.py']

    def listen(self, proc):
        def read():
            with proc.stdout:
                for line in proc.stdout:
                    try:
                        self.hub.inbox.put((self, proc, dict(json.loads(line))))
                    except (ValueError, TypeError):
                        pass
        threading.Thread(target=read, daemon=True).start()
        proc.wait()
        self.hub.inbox.put((self, proc, None))

    def send(self, **message):
        if self.proc:
            try:
                self.proc.stdin.write((json.dumps(message) + '\n').encode())
                self.proc.stdin.flush()
            except OSError:
                pass

    def ended(self, key, **kw):
        if self.proc:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
        self.proc, self.state, self.note, self.text = None, {}, 'stopped', (key, {'name': self.name, **kw})
        self.evicting = False
        if self.frame:
            self.frame.destroy()
            self.frame = None


class Hub:
    question = None
    restart = None

    def __init__(self, root, settings=SETTINGS, tools=TOOLS, page=Page,
                 max_warm=MAX_WARM_TOOLS, idle_evict=IDLE_EVICT_SEC):
        self.root, self.settings_path, self.cfg = root, settings, load_settings(settings)
        self.max_warm, self.idle_evict = max_warm, idle_evict
        self._last_evict_check = time.monotonic()
        self.crash = ''
        root.report_callback_exception = self.crashed
        self.inbox, self.page, self.closing, self.brushes = queue.Queue(), None, False, False
        self.tray, self.tray_hidden = None, False
        self.balloon = None
        self.back, self.refused = None, False
        self._fit_layout = self._fit_resizable = self._fit_topmost = self._shown_page = None
        self._theme_seq, self._theme_pending, self._theme_wait_job = 0, None, None
        self._bg_theme_job = None
        apply_ui_scale(root, scale_for(self.cfg['window_size'], window_room(self.cfg['pos'])))
        self.scale = root.ui_scale or root.winfo_fpixels('1i') / 96
        if root.ui_scale:
            self.cfg['size'] = [self.px(n) for n in TOOL_SIZE]
        root.title(TITLE)
        use_logo(root, HERE)
        self.menu = tk.Frame(root, width=self.px(MENU_W))
        self.menu.pack(side='left', fill='y')
        self.menu.pack_propagate(False)
        tk.Frame(self.menu, height=self.px(8)).pack()
        self.content = tk.Frame(root)
        self.content.pack(side='left', fill='both', expand=True)
        self.notice = tk.Frame(self.content, width=self.cfg['size'][0], height=self.cfg['size'][1])
        self.notice.pack_propagate(False)
        box = tk.Frame(self.notice)
        box.place(relx=0.5, rely=0.45, anchor='center')
        self.notice_text = tk.Label(box, font=(FONT, 10), justify='center')
        self.notice_text.grid(columnspan=2)
        box.columnconfigure((0, 1), weight=1, uniform='button')
        c = PALETTES[self.cfg['theme']]
        self.again, self.cancel, self.report_this = (
            RoundButton(box, '', (FONT, 9), command, self.px, chars=8, **self.button_look(c, main))
            for command, main in ((lambda: self.open(self.page), True), (self.refuse, False),
                                  (lambda: self.open_report('bug', error=self.tool_error(self.page)), False)))
        self.pages = [page(self, *tool) for tool in tools]
        self.picture = self.load_icon(os.path.join(HERE, 'assets', 'arky_{}.png'), ARKY_SIZES, 144)
        self.moods = {m: self.load_icon(os.path.join(HERE, 'assets', f'arky_{m}_{{}}.png'), ARKY_SIZES, 144) or self.picture
                      for m in ('happy', 'update', 'sad')}
        self.moods['idle'], self.mood = self.picture, 'idle'
        self.arky = tk.Label(self.menu, image=self.picture, bd=0)
        self.updates, self.check_var, self.news_on, self.bubble_images = queue.Queue(), tk.BooleanVar(root, self.cfg['updates']), False, {}
        self.best_notice, self.news_notice, self.notice_window = None, None, None
        self.next_notice_tick = 0
        self.usage_var = tk.BooleanVar(root, usage_stats.is_enabled(DATA))
        self.errors_var = tk.BooleanVar(root, error_reports.is_enabled(DATA))
        self.tray_var = tk.BooleanVar(root, self.cfg['close_to_tray'])
        self.ask_sending_soon = False
        self.manual, self.manual_job = None, None
        self.lang_var = tk.StringVar(root, self.cfg['language'])
        self.size_var = tk.StringVar(root, self.cfg['window_size'])
        self.version_label = tk.Label(self.menu, text=f'\u2699  v{VERSION}', font=(FONT, 9), bd=0, cursor='hand2',
                                      padx=self.px(10) + 1, pady=self.px(3) + 1, highlightthickness=0)
        self.version_size = self.version_label.winfo_reqwidth(), self.version_label.winfo_reqheight()
        self.version_label.configure(padx=0, pady=0, compound='center')
        self.version_label.bind('<Button-1>', self.version_menu)
        self.version_label.bind('<Enter>', lambda _e: self._paint_version(True))
        self.version_label.bind('<Leave>', lambda _e: self._paint_version(False))
        self.bubble = tk.Canvas(self.menu, width=self.px(BUBBLE[0]), height=self.px(BUBBLE[1]), highlightthickness=0, bd=0)
        self.bubble_back = self.bubble.create_image(0, 0, anchor='nw')
        self.news = self.bubble.create_text(self.px(12), self.px(11), anchor='nw', font=(FONT + ' Semibold', 9))
        self.news_level = self.bubble.create_text(self.px(12), self.px(10), anchor='nw', font=(FONT + ' Semibold', 9))
        self.news_close = tk.Label(self.bubble, text='\u2715', font=(FONT, 9), bd=0, cursor='hand2', width=2)
        self.bubble.create_window(self.px(BUBBLE[0] - 6), self.px(6), window=self.news_close, anchor='ne')
        self.news_close.bind('<Button-1>', lambda e: self.dismiss_news())
        self.news_button = tk.Label(self.bubble, compound='center', font=(FONT + ' Semibold', 9), bd=0, cursor='hand2')
        self.news_button_item = self.bubble.create_window(self.px(12), self.px(36), window=self.news_button, anchor='nw')
        self.news_button.bind('<Button-1>', lambda e: self.open_news())
        self.menu.bind('<Configure>', lambda e: self.seat_arky())
        self.use_language(self.cfg['language'])
        messagebox.setup(root, lambda: (self.colors, self.cfg['language']))
        root.bind('<Destroy>', self.destroy_tray, add='+')
        pos = self.cfg['pos']
        if pos and work_area(pos[0] + self.px(60), pos[1] + self.px(15)):
            root.geometry('+{}+{}'.format(*pos))
        self.apply_theme(self.cfg['theme'])
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.select(next(p for p in self.pages if p.key == self.cfg['tool']))
        self.poll_job = root.after(50, self.poll)
        self.check_updates()
        keep_awake(root)

    def px(self, n):
        return max(1, round(n * self.scale))

    @staticmethod
    def button_look(c, main):
        return {'behind': c['bg'], 'fill': c['gold' if main else 'hover'], 'fore': c['gold_fg' if main else 'fg']}

    def seat_arky(self):
        """Uses place so the window does not grow. Without room, hide Arky first (the notice matters more),
        then the bubble and the version number."""
        room = self.menu.winfo_height() - max(p.row.winfo_y() + p.row.winfo_reqheight() for p in self.pages) - self.px(12)
        y = self.px(4)
        parts = [(self.version_label, True), (self.arky, True), (self.bubble, self.news_on)]
        need = sum(w.winfo_reqheight() for w, on in parts if on)
        if need > room:
            parts[1], need = (self.arky, False), need - self.arky.winfo_reqheight()
        for widget, on in parts:
            if on and need <= room:
                widget.place(relx=0.5, rely=1, y=-y, anchor='s')
                y += widget.winfo_reqheight()
            else:
                widget.place_forget()

    def load_icon(self, pattern, sizes=ICON_SIZES, want=28):
        size = min(sizes, key=lambda n: abs(n - want * self.scale))
        try:
            return tk.PhotoImage(master=self.root, file=pattern.format(size))
        except tk.TclError:
            return ''

    def apply_theme(self, theme):
        self.put_question_off()
        self.cfg['theme'], self.colors = theme, PALETTES[theme]
        c = self.colors
        self.root.configure(bg=c['bg'])
        self.menu.configure(bg=c['menu'])
        self.menu.winfo_children()[0].configure(bg=c['menu'])
        self.arky.configure(bg=c['menu'])
        self._paint_version(False)
        self.bubble.configure(bg=c['menu'])
        self.bubble.itemconfigure(self.news, fill=c['fg'])
        self.news_close.configure(bg=c['panel'], fg=c['muted'], activebackground=c['panel'])
        self.news_button.configure(fg=c['gold_fg'], bg=c['panel'])
        if self.news_on:
            self.draw_bubble(short=self.manual in ('checking', 'latest'))
        self.redraw_notice_window()
        for w in (self.content, self.notice, self.notice_text.master):
            w.configure(bg=c['bg'])
        self.notice_text.configure(bg=c['bg'], fg=c['muted'])
        for button in (self.again, self.cancel, self.report_this):
            button.recolor(**self.button_look(c, button is self.again))
        self._fit_layout = None
        for p in self.pages:
            p.paint()
        self.title_bar()
        r, g, b = self.root.winfo_rgb(c['bg'])
        for hwnd in (user32.GetParent(self.root.winfo_id()), self.root.winfo_id()):
            old = user32.SetClassLongPtrW(hwnd, -10, gdi32.CreateSolidBrush(r >> 8 | g >> 8 << 8 | b >> 8 << 16))
            if self.brushes:
                gdi32.DeleteObject(old)
        self.brushes = True

    def title_bar(self):
        report.title_bar(self.root, self.colors)

    def check_updates(self):
        self.show_news()
        if self.cfg['updates'] and not 0 <= time.time() - self.cfg['checked'] < CHECK_EVERY:
            threading.Thread(target=lambda: self.updates.put(fetch_latest()), daemon=True).start()
        self.load_notices(notices.RETRY_SECONDS)

    def load_notices(self, max_age):
        base = report.feedback_url()
        if base and self.cfg['updates'] and not 0 <= time.time() - self.cfg['notices_checked'] < max_age:
            log = None if self.cfg['notices_failed'] else log_error
            self.cfg['notices_checked'], self.cfg['notices_failed'] = int(time.time()), True
            threading.Thread(target=lambda: self.updates.put(('notices', notices.fetch(base, log))), daemon=True).start()

    def got_notices(self, found):
        if found is not None:
            self.cfg['notices'], self.cfg['notices_failed'] = found, False
            self.cfg['notices_hidden'] = notices.prune_hidden(self.cfg['notices_hidden'], found)
        self.save()
        self.show_news()

    def pick_notice(self):
        if not self.cfg['updates']:
            return None
        return notices.pick(self.cfg['notices'], self.page.key, VERSION, self.cfg['notices_hidden'], time.time())

    def tick_notices(self):
        if time.monotonic() < self.next_notice_tick:
            return
        self.next_notice_tick = time.monotonic() + NOTICE_TICK
        self.load_notices(notices.RETRY_SECONDS if self.cfg['notices_failed'] else notices.REFRESH_SECONDS)
        if self.pick_notice() != self.best_notice:
            self.show_news()

    def open_news(self):
        if not self.news_notice:
            return webbrowser.open(RELEASES)
        if self.notice_window:
            self.notice_window.close()
        self.notice_window = NoticeWindow(self.root, self.news_notice, self.colors, self.cfg['language'], self.hide_notice)

    def redraw_notice_window(self):
        if self.notice_window and self.notice_window.is_open():
            self.notice_window.render(self.colors, self.cfg['language'])

    def hide_notice(self, notice):
        self.cfg['notices_hidden'] = notices.parse_hidden([*self.cfg['notices_hidden'], notices.mark(notice)])
        self.save()
        if self.notice_window and self.notice_window.notice == notice:
            self.notice_window.close()
        self.show_news()

    def remember_latest(self, tag):
        if tag:
            self.cfg['latest'], self.cfg['checked'] = tag, int(time.time())
            self.save()

    def got_latest(self, tag):
        self.remember_latest(tag)
        self.show_news()

    def check_now(self):
        if self.manual == 'checking':
            return
        self.set_manual('checking')
        threading.Thread(target=lambda: self.updates.put(('manual', fetch_latest())), daemon=True).start()

    def got_manual(self, tag):
        self.remember_latest(tag)
        if not tag:
            self.set_manual('failed')
            if messagebox.askyesno(TITLE, t('check_failed'), parent=self.root):
                webbrowser.open(RELEASES)
            self.set_manual(None)
        else:
            newer = version_tuple(tag) > version_tuple(VERSION)
            self.set_manual('news' if newer else 'latest')
            self.manual_job = self.root.after(MANUAL_ANSWER_MS, lambda: self.set_manual('news_answered' if newer else None))

    def set_manual(self, state):
        if self.manual_job:
            self.root.after_cancel(self.manual_job)
            self.manual_job = None
        self.manual = state
        self.show_news()

    def show_news(self):
        latest = self.cfg['latest']
        newer = version_tuple(latest) > version_tuple(VERSION)
        news = newer and (self.manual in ('news', 'news_answered') or (self.cfg['updates'] and version_tuple(latest) > version_tuple(self.cfg['dismissed'])))
        say = None
        if self.manual in ('checking', 'latest'):
            say = t('checking') if self.manual == 'checking' else t('up_to_date', version=VERSION)
        notice = self.best_notice = self.pick_notice()
        if self.manual in ('checking', 'latest', 'news') or (notice and news and notice['level'] != 'warning'):
            notice = None
        self.news_notice = notice
        self.news_on = bool(say or notice) or news
        if self.news_on:
            if notice:
                headline, wrap = notice['title'][self.cfg['language']], self.px(BUBBLE[0] - 24)
            else:
                headline, wrap = say or t('news', version=latest.lstrip('v')), self.px(BUBBLE[0] - 40) if say else 0
            self.bubble.itemconfigure(self.news, text=headline, width=wrap)
            self.bubble.itemconfigure(self.news_level, text=notices.text('level_' + notice['level'], self.cfg['language'])
                                      if notice else '')
            self.news_button.configure(text=notices.text('view', self.cfg['language']) if notice else t('download'))
            self.bubble.itemconfigure(self.news_button_item, state='hidden' if say else 'normal')
            self.draw_bubble(short=bool(say))
        self.arky_mood()
        self.root.update_idletasks()
        self.seat_arky()

    def arky_mood(self):
        if self.manual == 'failed' or any(p.failed for p in self.pages):
            mood = 'sad'
        elif self.manual == 'latest':
            mood = 'happy'
        elif self.news_notice:
            mood = 'sad' if self.news_notice['level'] == 'warning' else 'idle'
        elif self.news_on and self.manual != 'checking':
            mood = 'update'
        else:
            mood = 'idle'
        if mood != self.mood:
            self.mood = mood
            self.arky.configure(image=self.moods[mood])

    def draw_bubble(self, short=False):
        c, px, w, h = self.colors, self.px, self.px(BUBBLE[0]), self.px(BUBBLE[1])
        notice, button_y = self.news_notice, self.px(36)
        self.bubble.coords(self.news, px(12), px(27 if notice else 11))
        if notice:
            self.bubble.itemconfigure(self.news_level, fill=c['warn' if notice['level'] == 'warning' else 'muted'])
            button_y = self.bubble.bbox(self.news)[3] + px(8)
            h = button_y + px(36) + px(BUBBLE_TAIL)
        self.bubble.coords(self.news_button_item, px(12), button_y)
        if short:
            self.bubble.update_idletasks()
            h = self.bubble.bbox(self.news)[3] + px(10) + px(BUBBLE_TAIL)
        key = (self.cfg['theme'], h)
        if key not in self.bubble_images:
            tip = round(w * 0.42)
            self.bubble_images[key] = (
                rounded_image(self.root, w, h, px(BOX_RADIUS), c['menu'], c['panel'], c['card_line'],
                              (tip - px(4), tip + px(10), tip - px(6), px(BUBBLE_TAIL))),
                rounded_image(self.root, w - px(24), px(26), px(CONTROL_RADIUS), c['panel'], c['gold']))
        back, button = self.bubble_images[key]
        self.bubble.configure(height=h)
        self.bubble.itemconfigure(self.bubble_back, image=back)
        self.news_button.configure(image=button)

    def dismiss_news(self):
        if self.manual in ('checking', 'latest'):
            self.set_manual(None)
            return
        if self.news_notice:
            self.hide_notice(self.news_notice)
            return
        self.cfg['dismissed'] = self.cfg['latest']
        self.save()
        self.set_manual(None)

    def _paint_version(self, hover):
        c = self.colors
        bg = c['hover'] if hover else mix(c['menu'], c['hover'], 0.45)
        fg = c['fg'] if hover else c['muted']
        edge = mix(c['menu'], c['fg'], 0.35 if hover else 0.18)
        self.version_face = rounded_image(self.root, *self.version_size, self.px(CONTROL_RADIUS), c['menu'], bg, edge)
        self.version_label.configure(image=self.version_face, bg=c['menu'], fg=fg)

    def version_menu(self, event):
        c = self.colors
        bd = mix(c['menu'], c['fg'], 0.28)
        menu = FlatMenu(self.root, tearoff=0, bd=0, bg=c['menu'], fg=c['fg'], activebackground=c['hover'], activeforeground=c['fg'],
                        selectcolor=c['fg'], border=bd)
        languages = FlatMenu(menu, tearoff=0, bd=0, bg=c['menu'], fg=c['fg'], activebackground=c['hover'], activeforeground=c['fg'],
                             selectcolor=c['fg'], border=bd)
        for code, name in LANGUAGES.items():
            languages.add_radiobutton(label=name, variable=self.lang_var, value=code, command=lambda: self.set_language(self.lang_var.get()))
        sizes = FlatMenu(menu, tearoff=0, bd=0, bg=c['menu'], fg=c['fg'], activebackground=c['hover'], activeforeground=c['fg'],
                         selectcolor=c['fg'], border=bd)
        sizes.add_radiobutton(label=t('follow_windows'), variable=self.size_var, value=FOLLOW_WINDOWS, command=self.choose_window_size)
        sizes.add_separator()
        fit = sizes_that_fit(window_room((self.root.winfo_x(), self.root.winfo_y())))
        for key, (w, h) in WINDOW_SIZES.items():
            if key in fit or key == self.cfg['window_size']:
                sizes.add_radiobutton(label=f'{w} × {h}', variable=self.size_var, value=key, command=self.choose_window_size)
        menu.add_cascade(label=t('menu_window_size'), menu=sizes)
        menu.add_cascade(label=t('menu_language'), menu=languages)
        menu.add_checkbutton(label=t('menu_close_tray'), variable=self.tray_var, command=self.toggle_close_tray)
        menu.add_separator()
        menu.add_checkbutton(label=t('menu_updates'), variable=self.check_var, command=self.toggle_updates)
        menu.add_command(label=t('menu_check'), command=self.check_now, state='disabled' if self.manual == 'checking' else 'normal')
        menu.add_separator()
        menu.add_checkbutton(label=t('menu_usage_stats'), variable=self.usage_var, command=self.toggle_usage_stats)
        menu.add_checkbutton(label=t('menu_error_reports'), variable=self.errors_var, command=self.toggle_error_reports)
        x = self.menu.winfo_rootx() + self.px(8)
        y = self.version_label.winfo_rooty() - self.px(4)
        menu.tk_popup(x, y, above=True, owner_key='hub_version')

    def can_restart(self):
        return not (self.closing or self.other_window_open() or any(p.state.get('busy') for p in self.pages))

    def choose_window_size(self):
        """Tk cannot zoom widgets it has already drawn, so the new size needs a new process."""
        choice = self.size_var.get()
        self.size_var.set(self.cfg['window_size'])
        if choice == self.cfg['window_size']:
            return
        text = t('size_restart')
        if choice in WINDOW_SIZES and WINDOW_SIZES[choice][0] < WINDOW_SIZE[0]:
            text += '\n\n' + t('size_small_text')
        if self.can_restart() and not messagebox.askokcancel(TITLE, text, parent=self.root):
            return
        if not self.can_restart():
            messagebox.showinfo(TITLE, t('size_busy'), parent=self.root)
            return
        self.restart = choice
        self.close(force=True)

    def toggle_close_tray(self):
        self.cfg['close_to_tray'] = self.tray_var.get()
        self.save()

    def show_tray(self):
        try:
            if not self.tray:
                self.tray = Tray(self.root, os.path.join(HERE, 'assets', 'arkysuite.ico'), self.restore_from_tray,
                                 self.tray_menu, self.balloon_clicked, self.reopen_from_tray)
            return self.tray.show()
        except OSError:
            return False

    def hide_to_tray(self):
        if not self.show_tray():
            messagebox.showerror(TITLE, t('tray_failed'), parent=self.root)
            return
        if self.root.state() == 'normal':
            self.cfg['pos'] = [self.root.winfo_x(), self.root.winfo_y()]
        self.tray_hidden = True
        self.root.withdraw()

    def restore_from_tray(self):
        self.tray_hidden = False
        self._fit_layout = None
        if not any(page.state.get('hidden') for page in self.pages):
            self.root.deiconify()
            self.root.lift()

    def reopen_from_tray(self):
        if self.tray_hidden:
            self.restore_from_tray()

    def tray_menu(self, x, y):
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label=t('menu_restore'), command=self.restore_from_tray)
        menu.add_separator()
        menu.add_command(label=t('menu_exit'), command=self.exit_from_tray)
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def exit_from_tray(self):
        self.restore_from_tray()
        self.restart = None
        self.close(force=True)

    def notify_run(self, page, failed):
        if self.tray_hidden and not self.closing and self.tray:
            self.balloon = page
            self.tray.notify(page.name, t('run_stopped_check' if failed else 'run_finished'))

    def balloon_clicked(self):
        page, self.balloon = self.balloon, None
        self.restore_from_tray()
        if page:
            self.select(page)

    def destroy_tray(self, event):
        if event.widget is self.root:
            if self.tray:
                self.tray.close()

    def use_language(self, code):
        _text.set_language(code)
        self.cfg['language'] = code
        self.lang_var.set(code)
        self.cancel.configure(text=t('btn_cancel'))
        self.report_this.configure(text=t('btn_report_this'))
        self._fit_layout = None

    def set_language(self, code, source=None):
        if code not in LANGUAGES or code == self.cfg['language']:
            return
        self.put_question_off()
        self.use_language(code)
        for p in self.pages:
            if p is not source:
                p.send(language=code)
        self.show_news()
        self.redraw_notice_window()
        for p in self.pages:
            p.paint()
        if not self.page.ready:
            self.show()

    def toggle_updates(self):
        self.cfg['updates'] = self.check_var.get()
        self.save()
        if self.notice_window and not self.cfg['updates']:
            self.notice_window.close()
        self.check_updates()

    def toggle_usage_stats(self, ask=None):
        self.toggle_opt_in(usage_stats, 'usage_stats', self.usage_var, ask)

    def toggle_error_reports(self, ask=None):
        self.toggle_opt_in(error_reports, 'error_reports', self.errors_var, ask)

    def toggle_opt_in(self, feature, message, var, ask):
        if not var.get():
            return self.choose_opt_in(feature, message, var, False)
        var.set(False)
        if (ask or feature.ask_consent)(self.root, self.colors, self.cfg['language']):
            self.choose_opt_in(feature, message, var, True)

    def choose_opt_in(self, feature, message, var, on):
        feature.set_enabled(on, DATA)
        var.set(feature.is_enabled(DATA))
        if var.get() or not on:
            for p in self.pages:
                p.send(**{message: on})

    @staticmethod
    def has_chosen_sending():
        return any(os.path.exists(feature.state_path(DATA)) for feature in (usage_stats, error_reports))

    def tool_was_used(self):
        if not self.cfg['ask_sending'] and not self.has_chosen_sending():
            self.cfg['ask_sending'] = True
            self.save()

    def other_window_open(self):
        tcl = self.root.tk
        return bool(tcl.call('grab', 'current', '.')) or any(
            str(tcl.call('winfo', 'toplevel', w)) == w and tcl.getboolean(tcl.call('winfo', 'viewable', w))
            for w in tcl.splitlist(tcl.call('winfo', 'children', '.')))

    def can_ask_about_sending(self):
        return (self.ask_sending_soon and self.cfg['ask_sending'] and not self.closing and self.root.winfo_viewable()
                and not self.other_window_open() and not any(p.state.get('busy') for p in self.pages)
                and user32.GetForegroundWindow() == user32.GetAncestor(self.root.winfo_id(), 2))

    def question_opened(self, win):
        self.question = win

    def put_question_off(self):
        if self.question is not None:
            self.question.destroy()

    def ask_about_sending(self):
        """Ask once: never pop up while a tool runs or the user is in another window; no asking once set in the menu."""
        self.ask_sending_soon = False
        if not self.has_chosen_sending():
            names = [t('menu_usage_stats'), t('menu_error_reports')]
            answer = opt_in.ask_about_sending(self.root, self.colors, self.cfg['language'], names, self.question_opened)
            self.question = None
            if answer is None:
                self.ask_sending_soon = True
                return
            self.choose_opt_in(usage_stats, 'usage_stats', self.usage_var, answer[0])
            self.choose_opt_in(error_reports, 'error_reports', self.errors_var, answer[1])
        self.cfg['ask_sending'] = False
        self.save()

    def select(self, page):
        if page is self.page:
            return
        prev = self.page
        if prev and not self.must_ask(prev):
            self.back = prev
        now = time.monotonic()
        if prev:
            prev.last_used = now
        page.last_used = now
        self.page, self.cfg['tool'], self.refused = page, page.key, False
        if prev is not None and prev.proc:
            prev.send(active=False)
        if page.proc is None and page.note == 'not_open' and not self.must_ask(page):
            page.start()
        elif page.proc:
            if page.state.get('theme') != self.cfg['theme']:
                page.send(theme=self.cfg['theme'])
            page.send(active=True)
        self.ask_sending_soon = self.cfg['ask_sending']
        self.show()
        self.show_news()

    def must_ask(self, page):
        return page.key in CLICKERS and page.key not in self.cfg['accepted']

    def open(self, page):
        if self.refused:
            self.refused = False
            return self.show()
        if self.must_ask(page):
            self.cfg['accepted'].append(page.key)
            self.save()
        page.start()
        self.show()

    def refuse(self):
        if self.back:
            return self.select(self.back)
        self.refused, self.page.text = True, ('not_opened', {'name': self.page.name})
        self.show()

    def show(self):
        page = self.page
        target = page.frame if page.ready else self.notice
        children = self.content.winfo_children()
        repacked = False
        for w in children:
            if w is not target and w.winfo_manager():
                w.pack_forget()
                repacked = True
        if target is self.notice:
            ask, gap = self.must_ask(page) and not self.refused, self.px(14)
            self.notice_text.configure(text=t('warning', name=page.name) if ask else t(page.text[0], **page.text[1]) if page.proc is None
                                       else t('starting_name', name=page.name))
            self.again.grid_remove()
            self.cancel.grid_remove()
            self.report_this.grid_remove()
            if ask:
                self.again.configure(text=t('btn_accept'))
                self.again.grid(row=1, column=0, columnspan=1, sticky='e', padx=self.px(5), pady=(gap, 0))
                self.cancel.grid(row=1, column=1, sticky='w', padx=self.px(5), pady=(gap, 0))
            elif page.proc is None:
                self.again.configure(text=t('btn_start'))
                if page.failed:
                    self.again.grid(row=1, column=0, columnspan=1, sticky='ew', padx=self.px(5), pady=(gap, 0))
                    self.report_this.grid(row=1, column=1, sticky='ew', padx=self.px(5), pady=(gap, 0))
                else:
                    self.again.grid(row=1, column=0, columnspan=2, sticky='', padx=0, pady=(gap, 0))
            box = self.notice_text.master
            box.update_idletasks()
            self.notice.configure(width=max(self.cfg['size'][0], self.px(TOOL_SIZE[0]), box.winfo_reqwidth() + 2 * gap),
                                  height=max(self.cfg['size'][1], self.px(TOOL_SIZE[1]), box.winfo_reqheight() + 2 * gap))
        else:
            if page.frame.winfo_reqwidth() < 200 or self._fit_layout is None:
                page.frame.update_idletasks()
            self.cfg['size'] = [max(200, page.frame.winfo_reqwidth()), max(200, page.frame.winfo_reqheight())]
            self.notice.configure(width=self.cfg['size'][0], height=self.cfg['size'][1])
        if target.winfo_manager() != 'pack' or repacked:
            target.pack(fill='both', expand=True)
        self.fit()
        prev = self._shown_page
        self._shown_page = page
        if prev is not None and prev is not page:
            prev.paint()
        page.paint()

    def fit(self):
        root, s = self.root, self.page.state if self.page.ready else {}
        compact = bool(s.get('compact'))
        w, h = s.get('minsize') or (1, 1)
        resizable = bool(s.get('resizable', True))
        topmost = bool(s.get('topmost', False))
        target = self.page.frame if self.page.ready else self.notice
        layout_key = (compact, w, h, target.winfo_reqwidth(), target.winfo_reqheight(), root.state())
        if layout_key != self._fit_layout:
            if compact:
                self.menu.pack_forget()
            elif not self.menu.winfo_manager():
                self.menu.pack(side='left', fill='y', before=self.content)
            menu_w = self.menu.winfo_reqwidth() if w > 1 else 0
            root.minsize(w + menu_w, h)
            root.geometry('')
            root.update_idletasks()
            if menu_w and self.menu.winfo_reqwidth() != menu_w:
                root.minsize(w + self.menu.winfo_reqwidth(), h)
            self.keep_on_screen()
            self._fit_layout = layout_key
        if resizable != self._fit_resizable:
            self.allow_resize(resizable)
            self._fit_resizable = resizable
        if topmost != self._fit_topmost:
            root.attributes('-topmost', topmost)
            self._fit_topmost = topmost

    def allow_resize(self, free):
        """Not root.resizable: Tk rebuilds the whole window, which flashes white on every tool switch."""
        hwnd = user32.GetParent(self.root.winfo_id())
        old = user32.GetWindowLongW(hwnd, -16)
        new = old | 0x50000 if free else old & ~0x50000
        if new != old:
            user32.SetWindowLongW(hwnd, -16, new)
            user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x37)

    def keep_on_screen(self):
        self.root.update_idletasks()
        x, y, w, h = self.root.winfo_x(), self.root.winfo_y(), self.root.winfo_reqwidth(), self.root.winfo_reqheight()
        area = work_area(x + self.px(60), y + self.px(15))
        if area and self.root.state() == 'normal':
            # The title bar and the frame keep their Windows size in a small window.
            new = (max(area[0], min(x, area[2] - w - max(16, self.px(16)))),
                   max(area[1], min(y, area[3] - h - max(40, self.px(40)))))
            if new[0] < x or new[1] < y:
                self.root.geometry('+{}+{}'.format(min(x, new[0]), min(y, new[1])))

    def poll(self):
        fast = self._theme_pending is not None or any(p.proc is not None and not p.ready for p in self.pages)
        self.poll_job = self.root.after(10 if fast else 20, self.poll)
        keep_ui_scale(self.root)
        if self.tray:
            self.tray.poll()
            if not self.tray.window:
                return
        while not self.updates.empty():
            got = self.updates.get()
            if isinstance(got, tuple):
                (self.got_notices if got[0] == 'notices' else self.got_manual)(got[1])
            else:
                self.got_latest(got)
        self.tick_notices()
        while not self.inbox.empty():
            page, proc, message = self.inbox.get()
            if proc is not page.proc:
                continue
            if message is None:
                if self.tool_ended(page, proc.returncode):
                    return
            else:
                self.tool_said(page, message)
            self.arky_mood()
        if self.can_ask_about_sending():
            self.ask_about_sending()
        now = time.monotonic()
        if now - self._last_evict_check >= 5.0:
            self._last_evict_check = now
            self._trim_idle_tools(now)

    def _can_evict(self, page):
        return (page is not self.page and page.proc is not None and page.ready and not page.evicting
                and not page.state.get('busy') and not page.state.get('loading')
                and not page.state.get('asks_to_report'))

    def _evict_page(self, page):
        page.evicting = True
        page.send(close=True)

    def _trim_idle_tools(self, now=None):
        if self.closing:
            return
        now = time.monotonic() if now is None else now
        open_pages = [p for p in self.pages if p.proc is not None and not p.evicting]
        evicted = 0
        if self.max_warm is not None and len(open_pages) > self.max_warm:
            candidates = sorted((p for p in open_pages if self._can_evict(p)), key=lambda p: p.last_used)
            for p in candidates:
                if len(open_pages) - evicted <= self.max_warm:
                    break
                self._evict_page(p)
                evicted += 1
        if self.idle_evict is not None:
            for p in open_pages:
                if self._can_evict(p) and now - p.last_used >= self.idle_evict:
                    self._evict_page(p)

    def _sync_bg_theme(self):
        self._bg_theme_job = None
        theme = self.cfg['theme']
        for p in self.pages:
            if p.proc and p is not self.page:
                p.send(theme=theme)

    def _switch_theme(self, new_theme, source_page=None):
        if new_theme not in PALETTES or new_theme == self.cfg['theme']:
            return
        from ui_style import begin_theme_fade
        self._theme_seq += 1
        seq = self._theme_seq
        if self._theme_wait_job is not None:
            try:
                self.root.after_cancel(self._theme_wait_job)
            except tk.TclError:
                pass
            self._theme_wait_job = None
        if self._bg_theme_job is not None:
            try:
                self.root.after_cancel(self._bg_theme_job)
            except tk.TclError:
                pass
            self._bg_theme_job = None
        shown = begin_theme_fade(self.root)
        self.apply_theme(new_theme)
        active = self.page if self.page and self.page.ready else None
        if active is not None and active.proc:
            active.send(theme=new_theme, theme_ack=seq)
        if active is not None and shown:
            self._theme_pending = seq
            self._theme_wait_job = self.root.after(180, lambda s=seq: self._complete_theme_fade(s))
        else:
            self._complete_theme_fade(seq)

    def _complete_theme_fade(self, seq):
        if seq != self._theme_seq:
            return
        if self._theme_wait_job is not None:
            try:
                self.root.after_cancel(self._theme_wait_job)
            except tk.TclError:
                pass
            self._theme_wait_job = None
        self._theme_pending = None
        from ui_style import animations_enabled, finish_theme_fade
        finish_theme_fade(self.root)
        if self._bg_theme_job is not None:
            try:
                self.root.after_cancel(self._bg_theme_job)
            except tk.TclError:
                pass
            self._bg_theme_job = None
        if animations_enabled():
            self._bg_theme_job = self.root.after(170, self._sync_bg_theme)
        else:
            self._sync_bg_theme()

    def tool_said(self, page, message):
        if message.pop('stay', False):
            self.closing, self.restart = False, None
            page.evicting = False
        was_busy, before = page.state.get('busy'), (page.state.get('status') or [None])[0]
        page.state.update(message)
        if was_busy and message.get('busy') is False:
            page.last_used = time.monotonic()
            self.run_ended(page, before)
        if message.get('used'):
            self.tool_was_used()
        if message.get('relaunch_admin'):
            self.relaunch_as_admin()
        if message.get('theme_toggle') and page is self.page:
            self._switch_theme('light' if self.cfg['theme'] == 'dark' else 'dark', source_page=page)
        elif 'theme' in message and page is self.page and message['theme'] != self.cfg['theme']:
            self._switch_theme(message['theme'], source_page=page)
        if 'theme_done' in message:
            self._complete_theme_fade(message['theme_done'])
        if 'language' in message:
            self.set_language(message['language'], page)
        for key in self.synced(page):
            if key in message and bool(message[key]) != self.cfg[key]:
                self.cfg[key] = bool(message[key])
                self.save()
                for p in self.pages:
                    if p is not page and key in self.synced(p):
                        p.send(**{key: self.cfg[key]})
        if 'hidden' in message:
            if message['hidden']:
                self.root.withdraw()
            elif not self.tray_hidden:
                self.root.deiconify()
                self.root.lift()
        if message.get('busy'):
            self.put_question_off()
        if {'busy', 'ready'} & set(message):
            self.tell_busy()
        if 'ready' in message:
            page.last_used = time.monotonic()
            page.send(active=(page is self.page))
            if page is self.page:
                self.show()
            if page.state.get('theme') != self.cfg['theme']:
                page.send(theme=self.cfg['theme'])
            for key in self.synced(page):
                if key in page.state and self.cfg[key] is not None and bool(page.state[key]) != self.cfg[key]:
                    page.send(**{key: self.cfg[key]})
            self._trim_idle_tools()
        elif page is self.page and page.ready and {'compact', 'resizable', 'minsize', 'topmost'} & set(message):
            self.fit()
        page.paint()

    @staticmethod
    def synced(page):
        return [key for key, group in SYNCED.items() if group is None or page.key in group]

    def run_ended(self, page, before):
        """End colour: 'bad' = stopped by an error, 'ok' = done, 'warn' = stopped by the user (Auto Repeat Battle,
        Idle Forge). Secret Shop reports done even on a user stop, but 'warn' (stopping) comes just before:
        the user is at the PC, so do not notify."""
        after = (page.state.get('status') or [None])[0]
        if after == 'bad' or (after == 'ok' and before != 'warn'):
            self.notify_run(page, after == 'bad')
        if after != 'bad' and before != 'accent':
            self.tool_was_used()
            self.ask_sending_soon = not page.state.get('asks_to_report')

    def tell_busy(self):
        """Two tools tapping the game at once would clash: tell each tool that another one is running."""
        for page in self.pages:
            page.send(blocked=next((p.name for p in self.pages if p is not page and p.state.get('busy')), None))

    def tool_ended(self, page, code):
        """Returns True if the hub window has closed."""
        was_ready, was_hidden, was_busy = page.ready, page.state.get('hidden'), page.state.get('busy')
        was_evicting = getattr(page, 'evicting', False)
        page.code = code
        if not was_evicting and (was_busy or not self.closing and (code or not was_ready)):
            log_error(f'{page.key} ended: exit code {(code or 0) & 0xFFFFFFFF:#x}, ready={was_ready}, busy={bool(was_busy)}')
        if code and was_busy and not self.closing:
            self.notify_run(page, True)
        if code:
            page.ended('error')
            error_reports.flush(DATA)
        elif was_ready:
            page.ended('closed')
            if was_evicting and not self.closing:
                page.note, page.text = 'not_open', ('', {})
        else:
            page.ended('own_window')
        self.tell_busy()
        if self.closing:
            return self.close_next()
        if was_evicting and not code and page is self.page:
            page.start()
        if was_hidden and not self.tray_hidden:
            self.root.deiconify()
        if page is self.page:
            self.show()
        page.paint()
        return False

    def open_report(self, kind, error=None):
        return report.open_report(self.root, kind, self.report_ctx(self.page), self.colors, self.cfg['language'], error=error)

    def report_ctx(self, page):
        """page None = the hub itself ('Arkysuite', key 'hub'). No network: latest is the saved result.
        make_file runs on a worker thread, so use file names only and never touch Tk."""
        key, folder = page.key if page else 'hub', LOGS
        names = ([page.key + '.log', page.key + '.prev.log'] if page
                 else [p.key + ext for p in self.pages for ext in ('.log', '.prev.log')]) + ['hub.log']

        def make_file():
            return [('logs/' + n, os.path.join(folder, n)) for n in names if os.path.isfile(os.path.join(folder, n))]
        return {'tool': page.name if page else TITLE, 'key': key, 'version': VERSION, 'data': DATA,
                'details': self.report_details,
                'last_error': lambda: self.tool_error(page) if page else self.crash,
                'log_tail': lambda: log_tail(os.path.join(folder, key + '.log')),
                'make_file': make_file, 'theme': lambda: self.cfg['theme'], 'busy': lambda: False, 'latest': lambda: self.cfg['latest']}

    def report_details(self):
        lines = []
        for p in self.pages:
            if p.proc:
                state = ('running' if p.state.get('busy') else 'open') if p.ready else 'starting'
                state += '' if p.code is None else f', last exit code {p.code}'
            elif p.code is not None:
                state = f'stopped, exit code {p.code}'
            else:
                state = 'not set up' if p.text[0] == 'not_set_up' else 'not open'
            lines.append((p.name, state))
        return lines

    def tool_error(self, page):
        if page is None or not page.failed:
            return ''
        text = log_tail(os.path.join(LOGS, page.key + '.log'))
        text = text[max(0, text.rfind('Traceback (most recent call last)')):].strip()
        lines = text.splitlines()
        if len(lines) > 1 and lines[0].startswith('Traceback'):
            return '\n'.join([lines[-1]] + lines[1:-1])
        return text

    def crashed(self, kind, value, tb, leaving=False):
        """Do not offer a report while a tool is running (no dialog over the game; the offer stays available).
        Must never raise another error."""
        text = ''.join(traceback.format_exception(kind, value, tb))
        self.crash = text.strip()
        log_error(text)
        try:
            if sys.stderr:
                sys.stderr.write(text)
            if not any(p.state.get('busy') for p in self.pages):
                report.ask_after_error(self.root, self.report_ctx(None), PALETTES[self.cfg['theme']], self.cfg['language'],
                                       ''.join(traceback.format_exception_only(kind, value)).strip())
        except Exception:
            log_error(traceback.format_exc())
        error_reports.capture('hub', kind, value, tb, leaving=leaving, data_dir=DATA)

    def excepthook(self, kind, value, tb):
        """The program exits after this, so wait until the report window is closed. Ctrl+C is not an error."""
        if issubclass(kind, KeyboardInterrupt):
            return sys.__excepthook__(kind, value, tb)
        self.crashed(kind, value, tb, leaving=True)
        win = report.window('hub')
        if win is not None:
            try:
                win.wait_window()
            except tk.TclError:
                pass

    def relaunch_as_admin(self, launcher=None):
        """Reopen the whole Hub elevated (e.g. when a Steam game runs as administrator)."""
        if self.closing or any(p.state.get('busy') for p in self.pages):
            return False
        self.save()
        release_instances()
        ok = (launcher or (lambda: relaunch_as_admin(script=__file__, frozen_args=None)))()
        if ok:
            self.close(force=True)
            return True
        single_instance('Local\\E7Tools', TITLE, front=False)
        lang = self.cfg.get('language')
        msg = ADMIN_TEXTS['admin_relaunch_fail']
        messagebox.showerror(TITLE, msg.get(lang, msg['en']), parent=self.root)
        return False

    def close(self, force=False):
        if not force and not self.closing and self.cfg.get('close_to_tray'):
            self.hide_to_tray()
            return
        if self.closing:
            busy = next((p for p in self.pages if p.proc), None)
            if busy and messagebox.askyesno(TITLE, t('still_finishing', name=busy.name), parent=self.root) and busy.proc:
                busy.proc.kill()
            return
        self.closing = True
        self.close_next()

    def close_next(self):
        page = next((p for p in self.pages if p.proc), None)
        if page:
            if page.state.get('busy'):
                self.select(page)
            if page.state.get('loading') and not page.ready:
                page.proc.kill()
            else:
                page.send(close=True)
            return False
        if self.root.state() == 'normal':
            self.cfg['pos'] = [self.root.winfo_x(), self.root.winfo_y()]
        if self.restart:
            self.cfg['window_size'], self.cfg['size'] = self.restart, None
            if self.root.state() == 'zoomed':
                self.cfg['pos'] = [self.root.winfo_rootx(), self.root.winfo_rooty()]
        try:
            self.save()
        except OSError:
            log_error(traceback.format_exc())
        self.root.after_cancel(self.poll_job)
        self.root.destroy()
        return True

    def save(self):
        try:
            report.write_json(self.settings_path, self.cfg)
        except PermissionError:
            # A program that only reads the file blocks replacing it, not writing it.
            with open(self.settings_path, 'w', encoding='utf-8') as f:
                json.dump(self.cfg, f, indent=1)


def run_script(script, args):
    """exe build: `Arkysuite.exe --run <file> ...` runs a tool like `python <file> ...`."""
    if script not in SCRIPTS:
        return 2
    path, folder = os.path.join(HERE, script), script.split('/')[0]
    os.environ['ARKYSUITE_DATA'] = os.path.join(DATA, folder)
    for name, fd in (('stdout', 1), ('stderr', 2)):
        try:
            setattr(sys, name, open(fd, 'w', encoding='utf-8', errors='replace', buffering=1, closefd=False))
        except OSError:
            setattr(sys, name, open(os.devnull, 'w', encoding='utf-8'))
    sys.argv, sys.path[:0] = [path, *args], [os.path.dirname(path)]
    error_reports.watch_threads(folder)
    faulthandler.enable()
    try:
        import importlib.machinery
        code = importlib.machinery.SourceFileLoader('__main__', path).get_code('__main__')
        runpy._run_module_code(code, None, '__main__', pkg_name='', script_name=path)
    except SystemExit as e:
        if isinstance(e.code, str):
            print(e.code, file=sys.stderr)
        return e.code if isinstance(e.code, int) else int(e.code is not None)
    except BaseException:
        traceback.print_exc()
        error_reports.capture(folder, *sys.exc_info(), leaving=True)
        return 1
    return 0


def open_again():
    """Call after the window is gone. A started copy must not find this one's single-instance lock."""
    release_instances()
    env = {**os.environ, 'PYINSTALLER_RESET_ENVIRONMENT': '1'}
    env.pop('ARKYSUITE_UI_SCALE', None)
    try:
        subprocess.Popen([sys.executable] if FROZEN else [sys.executable, os.path.abspath(__file__)], env=env)
    except OSError:
        log_error(traceback.format_exc())


def main():
    if FROZEN and sys.argv[1:2] == ['--run']:
        return run_script(sys.argv[2], sys.argv[3:])
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (OSError, AttributeError):
        pass
    mutex = single_instance('Local\\E7Tools', TITLE)
    if not mutex:
        reopen()
        return 0
    root = tk.Tk()
    try:
        hub = Hub(root)
    except Exception:
        log_error(traceback.format_exc())
        error_reports.capture('hub', *sys.exc_info(), leaving=True, data_dir=DATA)
        raise
    sys.excepthook = hub.excepthook
    error_reports.watch_threads('hub', DATA)
    error_reports.flush(DATA)
    root.mainloop()
    if hub.restart:
        open_again()
    return 0


if __name__ == '__main__':
    sys.exit(main())
