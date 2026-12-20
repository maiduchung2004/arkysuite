"""Arkysuite: một cửa sổ chung cho các tool Epic Seven. Chữ trên giao diện: tiếng Anh hoặc tiếng Việt (STRINGS).

Mỗi tool vẫn chạy ở tiến trình riêng, bằng môi trường Python riêng của nó, và vẽ vào một khung của cửa sổ này (hub_link.py).
Cửa sổ chung chỉ lo danh sách tool, cỡ và vị trí cửa sổ, ghim, màu sáng / tối, ngôn ngữ chung, việc đóng tool và báo khi có bản mới,
cùng Báo lỗi (shared/report.py: nút Báo lỗi này khi tool dừng vì lỗi, logs/hub.log). Chỉ dùng thư viện
có sẵn của Python.
"""
import ctypes
import json
import math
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
from tkinter import messagebox

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(HERE, 'shared'))
from hub_link import MENU_W, TOOL_SIZE, VERSION, keep_awake, single_instance, use_logo      # noqa: E402
from lang import Lang, detect as detect_language    # noqa: E402
from checklist import Checklist, SERVERS           # noqa: E402
from tray import Tray, reopen                       # noqa: E402
import report                                       # noqa: E402  (Báo lỗi / Góp ý: chỉ dùng thư viện có sẵn)
import support                                      # noqa: E402
import usage_stats                                  # noqa: E402
from flat_menu import FlatMenu                      # noqa: E402
from report import log_tail, mix, rgb, version_tuple    # noqa: E402  (tests gọi hub.<tên>)

TITLE = 'Arkysuite'
FROZEN = getattr(sys, 'frozen', False)             # bản .exe: dữ liệu người dùng nằm ngoài thư mục chương trình
DATA = os.path.join(os.environ['LOCALAPPDATA'], TITLE) if FROZEN else HERE
SETTINGS = os.path.join(DATA, 'settings.json')
LOGS = os.path.join(DATA, 'logs')
HUB_LOG_MAX = 200_000                               # byte: logs/hub.log lớn hơn thì chỉ giữ nửa mới nhất
# Bản .exe chỉ chạy được các file này qua --run
SCRIPTS = ('secret-shop/app.py', 'auto-repeat-battle/app.py', 'draft-helper/app.py', 'gear-check/app.py', 'idle-forge/app.py',
           'auto-labyrinth/app.py', 'draft-helper/art.py', 'draft-helper/stove.py', 'draft-helper/train.py')
FONT = 'Segoe UI'
# (mã, tên, thư mục, biểu tượng {cỡ} điểm ảnh)
TOOLS = [('secret-shop', 'Secret Shop', os.path.join(HERE, 'secret-shop'), os.path.join(HERE, 'assets', 'shop_{}.png')),
         ('auto-repeat-battle', 'Auto Repeat Battle', os.path.join(HERE, 'auto-repeat-battle'), os.path.join(HERE, 'assets', 'repeat_{}.png')),
         ('draft-helper', 'Draft Helper', os.path.join(HERE, 'draft-helper'), os.path.join(HERE, 'assets', 'draft_{}.png')),
         ('gear-check', 'Gear Check', os.path.join(HERE, 'gear-check'), os.path.join(HERE, 'assets', 'gear_{}.png')),
         ('idle-forge', "Artena's Idle Forge", os.path.join(HERE, 'idle-forge'), os.path.join(HERE, 'assets', 'forge_{}.png')),
         ('auto-labyrinth', 'Auto Labyrinth', os.path.join(HERE, 'auto-labyrinth'), os.path.join(HERE, 'assets', 'labyrinth_{}.png'))]
# Các tool tự bấm vào game: lần đầu mở phải đồng ý với cảnh báo 'warning'
CLICKERS = ('secret-shop', 'auto-repeat-battle', 'idle-forge', 'auto-labyrinth')
# Nút chung: bật / tắt ở một tool thì các tool cùng nhóm đổi theo (None = mọi tool). Âm thanh chung cho mọi tool; Ghim tách
# hai nhóm: ghim cửa sổ game (pin_game) và ghim cửa sổ tool lên trên (topmost)
SYNCED = {'sound': None,
          'pin_game': ('secret-shop', 'auto-repeat-battle', 'idle-forge', 'auto-labyrinth'),
          'topmost': ('draft-helper', 'gear-check')}
# Ngôn ngữ chung của cả Arkysuite: cửa sổ chung giữ cài đặt, báo cho các tool (hub_link), tool đổi thì báo lại để các tool khác đổi theo
LANGUAGES = {'en': 'English', 'vi': 'Tiếng Việt'}
STRINGS = {
    'not_open': {'en': 'Not open', 'vi': 'Chưa mở'},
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
    'menu_updates': {'en': 'Notify me of updates', 'vi': 'Báo khi có bản mới'},
    'menu_usage_stats': {'en': 'Share usage statistics', 'vi': 'Gửi thống kê sử dụng'},
    'menu_language': {'en': 'Language', 'vi': 'Ngôn ngữ'},
    'menu_checklist': {'en': 'Checklist', 'vi': 'Danh sách việc cần làm'},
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
ICON_SIZES, ARKY_SIZES = (16, 20, 24, 28, 32, 40, 48), (144, 180, 216, 288)
# Bản mới: chỉ hỏi số phiên bản của bản phát hành mới nhất (trang công khai, không đăng nhập), tối đa một lần mỗi CHECK_EVERY giây
LATEST_API = support.REPO_URL.replace('https://github.com/', 'https://api.github.com/repos/') + '/releases/latest'
RELEASES = report.RELEASES_URL
CHECK_EVERY = 24 * 3600
BUBBLE, BUBBLE_TAIL = (164, 82), 10                 # bong bóng thoại của Arky (px ở tỉ lệ 100 %), cao gồm cả đuôi
from theme import HUB_PALETTES as PALETTES
user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
user32.SetClassLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
user32.SetClassLongPtrW.restype = gdi32.CreateSolidBrush.restype = ctypes.c_void_p
gdi32.DeleteObject.argtypes = [ctypes.c_void_p]


def fetch_latest():
    """Tag của bản phát hành mới nhất trên GitHub (bỏ qua bản nháp, bản thử), None nếu không hỏi được. Chạy ở luồng riêng."""
    import urllib.request                           # chỉ nạp khi cần (~23 ms): bản .exe chạy file này trước mỗi tool
    req = urllib.request.Request(LATEST_API, headers={'User-Agent': f'{TITLE}/{VERSION}', 'Accept': 'application/vnd.github+json'})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            tag = json.load(r).get('tag_name')
    except (OSError, ValueError, AttributeError):
        return None
    return tag if version_tuple(tag) else None


def _triangle_distance(x, y, points):
    """Khoảng cách có dấu từ (x, y) tới tam giác (âm: bên trong)."""
    edges = [(points[(i + 1) % 3][0] - points[i][0], points[(i + 1) % 3][1] - points[i][1]) for i in range(3)]
    turn = 1 if edges[0][0] * edges[2][1] - edges[0][1] * edges[2][0] > 0 else -1
    near, side = math.inf, math.inf
    for (ax, ay), (ex, ey) in zip(points, edges):
        vx, vy = x - ax, y - ay
        k = min(1, max(0, (vx * ex + vy * ey) / (ex * ex + ey * ey)))
        near = min(near, (vx - ex * k) ** 2 + (vy - ey * k) ** 2)
        side = min(side, turn * (vx * ey - vy * ex))
    return -math.sqrt(near) if side > 0 else math.sqrt(near)


def rounded_image(master, w, h, radius, back, fill, edge=None, tail=None):
    """Khung bo góc khử răng cưa, vẽ bằng Python thuần (cửa sổ chung không dùng thư viện ngoài). back: màu phía sau; edge: viền 1 px;
    tail = (x trái, x phải, x mũi, cao): đuôi bong bóng thoại ở cạnh dưới, mũi chỉ xuống, thân khung cao h - cao."""
    body = h - (tail[3] if tail else 0)
    half_w, half_h = w / 2 - radius, body / 2 - radius
    tri = ((tail[0], body - radius - 2), (tail[1], body - radius - 2), (tail[2], h)) if tail else None    # cạnh trên nằm sâu trong thân
    back, line, fill = rgb(back), rgb(edge or fill), rgb(fill)
    # Các dòng ở đoạn thẳng giữa hai góc bo (trên đuôi) giống hệt nhau: tính một dòng rồi dùng lại; màu của mỗi độ phủ
    # cũng chỉ tính một lần. Ảnh ra giống hệt từng điểm ảnh, nhanh gấp 2-3 lần
    rows, straight, shades = [], None, {}
    for y in range(h):
        plain = radius >= 2 and abs(y + 0.5 - body / 2) <= half_h and not (tri and y + 1 >= tri[0][1])
        if plain and straight:
            rows.append(straight)
            continue
        row = []
        for x in range(w):
            qx, qy = abs(x + 0.5 - w / 2) - half_w, abs(y + 0.5 - body / 2) - half_h
            d = math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - radius
            if tri and y + 1 >= tri[0][1] and min(p[0] for p in tri) - 1 <= x <= max(p[0] for p in tri) + 1:
                d = min(d, _triangle_distance(x + 0.5, y + 0.5, tri))
            outer = min(1, max(0, 0.5 - d))
            inner = min(1, max(0, 0.5 - d - 1)) if edge else outer
            if (outer, inner) not in shades:
                shades[outer, inner] = '#' + ''.join(f'{round(b * (1 - outer) + e * (outer - inner) + f * inner):02x}'
                                                     for b, e, f in zip(back, line, fill))
            row.append(shades[outer, inner])
        rows.append('{' + ' '.join(row) + '}')
        if plain:
            straight = rows[-1]
    image = tk.PhotoImage(master=master, width=w, height=h)
    image.put(' '.join(rows))
    return image


def load_settings(path=SETTINGS):
    try:
        with open(path, encoding='utf-8') as f:
            got = json.load(f)
    except (OSError, ValueError):
        got = {}
    got = got if isinstance(got, dict) else {}
    pairs = {k: got.get(k) for k in ('pos', 'size')}
    accepted = got.get('accepted') if isinstance(got.get('accepted'), list) else []
    checklist = got.get('checklist')
    checklist = checklist if isinstance(checklist, dict) else {}
    progress = checklist.get('progress')
    progress = {k: v for k, v in progress.items() if k in SERVERS and isinstance(v, dict)} if isinstance(progress, dict) else {}
    server = checklist.get('server')
    good = {k: v for k, v in pairs.items() if isinstance(v, list) and len(v) == 2 and all(type(n) is int for n in v)}
    return {'theme': got.get('theme') if got.get('theme') in ('light', 'dark') else 'dark',
            'language': got.get('language') if got.get('language') in LANGUAGES else detect_language(),
            'tool': got.get('tool') if got.get('tool') in [t[0] for t in TOOLS] else TOOLS[0][0],
            'pos': good.get('pos'), 'size': good.get('size') or [640, 560],
            'accepted': [k for k in CLICKERS if k in accepted],
            'checklist': {'server': server if isinstance(server, str) and server in SERVERS else '',
                          'enabled': checklist.get('enabled') is True, 'progress': progress},
            'updates': got.get('updates') if isinstance(got.get('updates'), bool) else True,           # báo khi có bản mới
            # Nút chung của các tool (SYNCED). None = chưa biết (cài đặt từ bản 1.8.0 trở về trước): tool giữ lựa chọn đã lưu của
            # nó, cửa sổ chung lấy theo tool đầu tiên báo lên
            **{k: got.get(k) if isinstance(got.get(k), bool) else None for k in SYNCED},
            'close_to_tray': got.get('close_to_tray') is True,                                        # bấm X thu xuống khay hệ thống
            'checked': got.get('checked') if type(got.get('checked')) is int else 0,                    # lần cuối hỏi GitHub
            'latest': got.get('latest') if version_tuple(got.get('latest')) else None,
            'dismissed': got.get('dismissed') if version_tuple(got.get('dismissed')) else None}                # bản mới đã bấm × để ẩn


def log_error(text):
    """Nối lỗi của chính cửa sổ chung vào logs/hub.log (bản .exe không có cửa sổ dòng lệnh: lỗi chỉ còn ở đây). File lớn hơn
    HUB_LOG_MAX byte thì chỉ giữ nửa mới nhất, bắt đầu ở đầu một dòng."""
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
        pass                                        # không ghi được log (ổ đầy, không có quyền): bỏ qua


def work_area(x, y):
    """Vùng dùng được (trừ taskbar) của màn hình chứa điểm (x, y), None nếu điểm đó nằm ngoài mọi màn hình."""
    class Info(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('full', wintypes.RECT), ('work', wintypes.RECT), ('flags', wintypes.DWORD)]
    user32.MonitorFromPoint.restype = ctypes.c_void_p
    monitor, info = user32.MonitorFromPoint(wintypes.POINT(x, y), 0), Info(ctypes.sizeof(Info))
    if not monitor or not user32.GetMonitorInfoW(ctypes.c_void_p(monitor), ctypes.byref(info)):
        return None
    return info.work.left, info.work.top, info.work.right, info.work.bottom


class Page:
    """Một tool: dòng trong danh sách, khung chứa giao diện của nó và tiến trình của nó."""

    def __init__(self, hub, key, name, folder, icon):
        self.hub, self.key, self.name, self.folder = hub, key, name, folder
        self.proc, self.frame, self.state, self.note = None, None, {}, 'not_open'      # note: khoá chữ của dòng trạng thái
        self.code = None                            # mã thoát của lần chạy trước (thông tin kỹ thuật khi báo lỗi)
        self.text = ('', {})                        # lời báo ở chỗ của tool khi nó không chạy: (khoá chữ, tham số), xem ended
        self.hovered = False
        self.row = tk.Frame(hub.menu, cursor='hand2')
        self.row.pack(fill='x')
        self.mark = tk.Frame(self.row, width=hub.px(3))
        self.mark.pack(side='left', fill='y')
        # Hình của game (make_icons.py); bản _light_ có chung một mức bóng cho giao diện sáng, thiếu thì dùng chung bản tối
        dark = hub.load_icon(icon)
        self.icons = {'dark': dark, 'light': hub.load_icon(icon.replace('_{}', '_light_{}')) or dark}
        self.image = tk.Label(self.row, image=self.icons[hub.cfg['theme']], bd=0, width=hub.px(34))
        self.image.pack(side='left', padx=hub.px(6), pady=hub.px(5))
        box = tk.Frame(self.row)
        box.pack(side='left', fill='x', expand=True, padx=(0, hub.px(10)))
        self.title = tk.Label(box, text=name, font=(FONT + ' Semibold', 10), anchor='w', bd=0, pady=0)
        self.title.pack(fill='x')
        self.label = tk.Label(box, font=(FONT, 8), anchor='w', justify='left', bd=0, pady=0,
                              wraplength=hub.px(MENU_W - 59))      # trừ vạch đánh dấu, biểu tượng và lề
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
        """Tool đã dừng vì lỗi và chưa mở lại (khung thông báo có nút Báo lỗi này)."""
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
        color, text = self.state.get('status') or ('muted', t(self.note))
        self.label.configure(text=text, fg=c.get(color, c['muted']))

    def start(self):
        """Mở tool trong khung mới. Lỗi của tool được ghi vào logs/<mã>.log; log của lần chạy trước thành logs/<mã>.prev.log."""
        python = [sys.executable, '--run'] if FROZEN else [os.path.join(self.folder, '.venv', 'Scripts', 'pythonw.exe')]
        if not FROZEN and not os.path.exists(os.path.join(self.folder, '.venv', 'installed.ok')):
            return self.ended('not_set_up', folder=self.folder)
        self.state, self.note = {}, 'starting'
        self.frame = tk.Frame(self.hub.content, container=True)
        os.makedirs(LOGS, exist_ok=True)
        path = os.path.join(LOGS, self.key + '.log')
        try:
            os.replace(path, os.path.join(LOGS, self.key + '.prev.log'))    # mở lại sau lỗi: lỗi vừa gặp vẫn còn để báo
        except OSError:
            pass                                    # lần đầu: chưa có log
        env = {**os.environ, 'ARKYSUITE_LANGUAGE': self.hub.cfg['language']}
        for key in SYNCED:                          # chưa biết (None): không gửi, tool dùng lựa chọn đã lưu của nó
            name, value = 'ARKYSUITE_' + key.upper(), self.hub.cfg[key]
            env.pop(name, None)
            if value is not None:
                env[name] = '1' if value else '0'
        if not FROZEN:                              # log của tool là UTF-8 như bản .exe (run_script), không theo bảng mã ANSI
            env['PYTHONIOENCODING'] = 'utf-8:backslashreplace'      # của Windows: tên người dùng có dấu không thoát khỏi report.scrub
        with open(path, 'w', encoding='utf-8') as log:
            self.proc = subprocess.Popen([*python, *self.command(), '--embed', str(self.frame.winfo_id()), self.hub.cfg['theme']],
                                         cwd=self.folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, env=env)
        threading.Thread(target=self.listen, args=(self.proc,), daemon=True).start()

    def command(self):
        return [self.key + '/app.py' if FROZEN else 'app.py']

    def listen(self, proc):
        """Luồng riêng: chuyển tin của tool vào hàng đợi; tool thoát thì báo None."""
        def read():
            with proc.stdout:
                for line in proc.stdout:
                    try:
                        self.hub.inbox.put((self, proc, dict(json.loads(line))))
                    except (ValueError, TypeError):
                        pass                        # không phải tin của hub_link
        threading.Thread(target=read, daemon=True).start()
        proc.wait()
        self.hub.inbox.put((self, proc, None))

    def send(self, **message):
        if self.proc:
            try:
                self.proc.stdin.write((json.dumps(message) + '\n').encode())
                self.proc.stdin.flush()
            except OSError:
                pass                                # tool vừa thoát: listen() sẽ báo

    def ended(self, key, **kw):
        """Tool đã thoát hoặc không mở được; khoá chữ của lời báo hiện ở chỗ của tool (tên tool tự thêm vào)."""
        if self.proc:
            try:
                self.proc.stdin.close()
            except OSError:
                pass                                # còn tin chưa gửi được
        self.proc, self.state, self.note, self.text = None, {}, 'stopped', (key, {'name': self.name, **kw})
        if self.frame:
            self.frame.destroy()
            self.frame = None


class Hub:
    def __init__(self, root, settings=SETTINGS, tools=TOOLS, page=Page):
        self.root, self.settings_path, self.cfg = root, settings, load_settings(settings)
        self.crash = ''                             # lỗi gần nhất của chính cửa sổ chung (traceback), cho báo lỗi
        root.report_callback_exception = self.crashed       # lỗi trong hàm Tk gọi: ghi vào logs/hub.log, mời báo lỗi
        self.inbox, self.page, self.closing, self.brushes = queue.Queue(), None, False, False
        self.tray, self.tray_hidden = None, False
        self.balloon = None                         # tool của lời báo chạy xong / dừng vì lỗi đang hiện ở khay (None: lời nhắc Checklist)
        self.back, self.refused = None, False       # tool để quay lại khi không đồng ý; không đồng ý mà chưa có tool nào để quay lại
        self.scale = root.winfo_fpixels('1i') / 96
        root.title(TITLE)
        use_logo(root, HERE)
        self.menu = tk.Frame(root, width=self.px(MENU_W))
        self.menu.pack(side='left', fill='y')
        self.menu.pack_propagate(False)             # rộng cố định: trạng thái dài thì xuống dòng, cửa sổ không đổi cỡ theo chữ
        tk.Frame(self.menu, height=self.px(8)).pack()          # khoảng trống phía trên danh sách
        self.content = tk.Frame(root)
        self.content.pack(side='left', fill='both', expand=True)
        self.notice = tk.Frame(self.content, width=self.cfg['size'][0], height=self.cfg['size'][1])
        self.notice.pack_propagate(False)
        box = tk.Frame(self.notice)
        box.place(relx=0.5, rely=0.45, anchor='center')
        self.notice_text = tk.Label(box, font=(FONT, 10), justify='center')
        self.notice_text.grid(columnspan=2)
        box.columnconfigure((0, 1), weight=1, uniform='button')
        self.again, self.cancel = (tk.Button(box, font=(FONT, 9), relief='flat', bd=0, width=12, padx=self.px(6), pady=self.px(4), cursor='hand2',
                                             command=command)
                                   for command in (lambda: self.open(self.page), self.refuse))
        # Tool vừa dừng vì lỗi: nút Báo lỗi này cạnh nút Bắt đầu, cùng kiểu, rộng theo chữ (chữ tiếng Anh dài hơn 12 ký tự)
        self.report_this = tk.Button(box, font=(FONT, 9), relief='flat', bd=0, padx=self.px(10), pady=self.px(4), cursor='hand2',
                                     command=lambda: self.open_report('bug', error=self.tool_error(self.page)))
        self.pages = [page(self, *tool) for tool in tools]
        self.picture = self.load_icon(os.path.join(HERE, 'assets', 'arky_{}.png'), ARKY_SIZES, 144)
        # Bộ biểu cảm (make_logo.py): mặt hợp với tình huống, xem arky_mood; thiếu ảnh thì giữ mặt thường
        self.moods = {m: self.load_icon(os.path.join(HERE, 'assets', f'arky_{m}_{{}}.png'), ARKY_SIZES, 144) or self.picture
                      for m in ('happy', 'update', 'sad')}
        self.moods['idle'], self.mood = self.picture, 'idle'
        self.arky = tk.Label(self.menu, image=self.picture, bd=0)
        # Góc dưới danh sách: số phiên bản (bấm vào: bật / tắt báo bản mới), trên đó Arky; có bản mới thì Arky nói trong bong bóng
        # thoại: một dòng, một nút Download, × để ẩn tới bản sau. Tin không gấp nên không chặn, không hiện hộp thoại
        self.updates, self.check_var, self.news_on, self.bubble_images = queue.Queue(), tk.BooleanVar(root, self.cfg['updates']), False, {}
        self.usage_var = tk.BooleanVar(root, usage_stats.is_enabled(DATA))
        self.tray_var = tk.BooleanVar(root, self.cfg['close_to_tray'])
        self.manual, self.manual_job = None, None   # Kiểm tra bản cập nhật (menu dưới Arky): 'checking' / 'latest' / 'news'
        self.lang_var = tk.StringVar(root, self.cfg['language'])
        self.version_label = tk.Label(self.menu, text=f'\u2699  v{VERSION}', font=(FONT, 8), bd=0, cursor='hand2',
                                      padx=self.px(10), pady=self.px(3), highlightthickness=1)
        self.version_label.bind('<Button-1>', self.version_menu)
        self.version_label.bind('<Enter>', lambda _e: self._paint_version(True))
        self.version_label.bind('<Leave>', lambda _e: self._paint_version(False))
        self.bubble = tk.Canvas(self.menu, width=self.px(BUBBLE[0]), height=self.px(BUBBLE[1]), highlightthickness=0, bd=0)
        self.bubble_back = self.bubble.create_image(0, 0, anchor='nw')
        self.news = self.bubble.create_text(self.px(12), self.px(11), anchor='nw', font=(FONT + ' Semibold', 9))
        self.news_close = tk.Label(self.bubble, text='\u2715', font=(FONT, 8), bd=0, cursor='hand2', width=2)
        self.bubble.create_window(self.px(BUBBLE[0] - 6), self.px(6), window=self.news_close, anchor='ne')
        self.news_close.bind('<Button-1>', lambda e: self.dismiss_news())
        self.news_button = tk.Label(self.bubble, compound='center', font=(FONT + ' Semibold', 9), bd=0, cursor='hand2')
        self.news_button_item = self.bubble.create_window(self.px(12), self.px(36), window=self.news_button, anchor='nw')
        self.news_button.bind('<Button-1>', lambda e: webbrowser.open(RELEASES))
        self.menu.bind('<Configure>', lambda e: self.seat_arky())
        self.use_language(self.cfg['language'])
        self.checklist = Checklist(root, self.cfg['checklist'], self.save, self.notify_checklist,
                                   lambda: self.cfg['language'])
        root.bind('<Destroy>', self.destroy_tray, add='+')
        pos = self.cfg['pos']
        if pos and work_area(pos[0] + self.px(60), pos[1] + self.px(15)):
            root.geometry('+{}+{}'.format(*pos))
        self.apply_theme(self.cfg['theme'])
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.select(next(p for p in self.pages if p.key == self.cfg['tool']))
        self.poll()
        self.check_updates()
        keep_awake(root)

    def px(self, n):
        return max(1, round(n * self.scale))

    def seat_arky(self):
        """Góc dưới danh sách, từ dưới lên: số phiên bản, Arky, bong bóng báo bản mới. Dùng place để cửa sổ không to thêm; không đủ
        chỗ thì ẩn Arky trước (tin báo quan trọng hơn), rồi tới bong bóng và số phiên bản."""
        room = self.menu.winfo_height() - max(p.row.winfo_y() + p.row.winfo_reqheight() for p in self.pages) - self.px(12)
        y = self.px(4)
        parts = [(self.version_label, True), (self.arky, True), (self.bubble, self.news_on)]
        need = sum(w.winfo_reqheight() for w, on in parts if on)
        if need > room:                             # bỏ Arky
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

    # ------------------------------------------------------------ màu
    def apply_theme(self, theme):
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
        for w in (self.content, self.notice, self.notice_text.master):
            w.configure(bg=c['bg'])
        self.notice_text.configure(bg=c['bg'], fg=c['muted'])
        self.again.configure(bg=c['gold'], fg=c['gold_fg'], activebackground=c['gold'], activeforeground=c['gold_fg'])
        self.cancel.configure(bg=c['hover'], fg=c['fg'], activebackground=c['hover'], activeforeground=c['fg'])
        self.report_this.configure(bg=c['hover'], fg=c['fg'], activebackground=c['hover'], activeforeground=c['fg'])
        for p in self.pages:
            p.paint()
        self.title_bar()
        # Phần cửa sổ mới lộ ra (đổi tool, đổi cỡ) được Windows tô màu nền ngay, không để đen / trắng trong lúc chờ Tk vẽ
        r, g, b = self.root.winfo_rgb(c['bg'])
        for hwnd in (user32.GetParent(self.root.winfo_id()), self.root.winfo_id()):         # hai lớp cửa sổ của Tk
            old = user32.SetClassLongPtrW(hwnd, -10, gdi32.CreateSolidBrush(r >> 8 | g >> 8 << 8 | b >> 8 << 16))       # GCLP_HBRBACKGROUND
            if self.brushes:
                gdi32.DeleteObject(old)
        self.brushes = True

    def title_bar(self):
        """Thanh tiêu đề theo màu đang dùng (Windows 11: cùng màu nền cửa sổ; bản cũ hơn: tối / sáng)."""
        report.title_bar(self.root, self.colors)

    # ------------------------------------------------------------ bản mới
    def check_updates(self):
        """Hỏi GitHub ở luồng riêng nếu lần hỏi trước đã quá CHECK_EVERY; giữa hai lần hỏi thì dùng kết quả đã lưu."""
        self.show_news()
        if self.cfg['updates'] and not 0 <= time.time() - self.cfg['checked'] < CHECK_EVERY:
            threading.Thread(target=lambda: self.updates.put(fetch_latest()), daemon=True).start()

    def remember_latest(self, tag):
        if tag:                                     # không hỏi được: không ghi lại, lần mở sau hỏi tiếp
            self.cfg['latest'], self.cfg['checked'] = tag, int(time.time())
            self.save()

    def got_latest(self, tag):
        self.remember_latest(tag)
        self.show_news()

    def check_now(self):
        """Kiểm tra bản cập nhật do người dùng bấm: hỏi GitHub ngay, kể cả khi đã tắt báo bản mới hay mới hỏi gần đây, và luôn
        trả lời trong bong bóng (đang kiểm tra / đã là bản mới nhất / có bản mới, kể cả bản đã bấm × trước đó). Không hỏi được
        thì báo bằng hộp thoại và mời mở trang tải về."""
        if self.manual == 'checking':
            return
        self.set_manual('checking')
        threading.Thread(target=lambda: self.updates.put(('manual', fetch_latest())), daemon=True).start()

    def got_manual(self, tag):
        self.remember_latest(tag)
        if not tag:
            self.set_manual('failed')                   # Arky buồn trong lúc hộp thoại báo không kiểm tra được còn mở
            if messagebox.askyesno(TITLE, t('check_failed'), parent=self.root):
                webbrowser.open(RELEASES)
            self.set_manual(None)
        elif version_tuple(tag) > version_tuple(VERSION):
            self.set_manual('news')
        else:
            self.set_manual('latest')
            self.manual_job = self.root.after(8000, lambda: self.set_manual(None))     # tin vui: tự ẩn sau 8 giây

    def set_manual(self, state):
        if self.manual_job:
            self.root.after_cancel(self.manual_job)
            self.manual_job = None
        self.manual = state
        self.show_news()

    def show_news(self):
        latest = self.cfg['latest']
        newer = version_tuple(latest) > version_tuple(VERSION)
        news = newer and (self.manual == 'news' or (self.cfg['updates'] and version_tuple(latest) > version_tuple(self.cfg['dismissed'])))
        say = None
        if self.manual in ('checking', 'latest'):   # chỉ có chữ, không có nút Tải về
            say = t('checking') if self.manual == 'checking' else t('up_to_date', version=VERSION)
        self.news_on = bool(say) or news
        if self.news_on:
            self.bubble.itemconfigure(self.news, text=say or t('news', version=latest.lstrip('v')),
                                      width=self.px(BUBBLE[0] - 40) if say else 0)
            self.bubble.itemconfigure(self.news_button_item, state='hidden' if say else 'normal')
            self.draw_bubble(short=bool(say))
        self.arky_mood()
        self.root.update_idletasks()
        self.seat_arky()                            # bong bóng vừa hiện / ẩn: cỡ danh sách không đổi nên không có <Configure>

    def arky_mood(self):
        """Mặt Arky theo tình huống: buồn khi một tool dừng vì lỗi hay không kiểm tra được bản cập nhật, vui khi vừa kiểm tra và
        đã là bản mới nhất, lấp lánh khi bong bóng báo có bản mới, còn lại mặt thường."""
        if self.manual == 'failed' or any(p.failed for p in self.pages):
            mood = 'sad'
        elif self.manual == 'latest':
            mood = 'happy'
        elif self.news_on and self.manual != 'checking':
            mood = 'update'
        else:
            mood = 'idle'
        if mood != self.mood:
            self.mood = mood
            self.arky.configure(image=self.moods[mood])

    def draw_bubble(self, short=False):
        """Nền bong bóng (màu nổi và viền mảnh như khung của các tool, bo 8 px) và nút Download (vàng như nút Start, bo 5 px),
        vẽ một lần cho mỗi bảng màu. short: bong bóng chỉ có chữ (không có nút), thấp vừa đủ cho chữ."""
        c, px, w, h = self.colors, self.px, self.px(BUBBLE[0]), self.px(BUBBLE[1])
        if short:
            self.bubble.update_idletasks()
            h = self.bubble.bbox(self.news)[3] + px(10) + px(BUBBLE_TAIL)
        key = (self.cfg['theme'], h)
        if key not in self.bubble_images:
            tip = round(w * 0.42)                   # mũi đuôi chỉ xuống đầu Arky
            self.bubble_images[key] = (
                rounded_image(self.root, w, h, px(8), c['menu'], c['panel'], mix(c['panel'], c['border'], 0.55),
                              (tip - px(4), tip + px(10), tip - px(6), px(BUBBLE_TAIL))),
                rounded_image(self.root, w - px(24), px(26), px(5), c['panel'], c['gold']))
        back, button = self.bubble_images[key]
        self.bubble.configure(height=h)
        self.bubble.itemconfigure(self.bubble_back, image=back)
        self.news_button.configure(image=button)

    def dismiss_news(self):
        if self.manual in ('checking', 'latest'):  # × trên tin "đang kiểm tra" / "đã là bản mới nhất": chỉ ẩn bong bóng
            self.set_manual(None)
            return
        self.manual = None
        self.cfg['dismissed'] = self.cfg['latest']
        self.save()
        self.show_news()

    def _paint_version(self, hover):
        c = self.colors
        bg = c['hover'] if hover else mix(c['menu'], c['hover'], 0.45)
        fg = c['fg'] if hover else c['muted']
        bd = mix(c['menu'], c['fg'], 0.35 if hover else 0.18)
        self.version_label.configure(bg=bg, fg=fg, highlightbackground=bd, highlightcolor=bd)

    def version_menu(self, event):
        c = self.colors
        bd = mix(c['menu'], c['fg'], 0.28)
        menu = FlatMenu(self.root, tearoff=0, bd=0, bg=c['menu'], fg=c['fg'], activebackground=c['hover'], activeforeground=c['fg'],
                        selectcolor=c['fg'], border=bd)
        menu.add_command(label=t('menu_checklist'), command=self.checklist.open)
        menu.add_separator()
        languages = FlatMenu(menu, tearoff=0, bd=0, bg=c['menu'], fg=c['fg'], activebackground=c['hover'], activeforeground=c['fg'],
                             selectcolor=c['fg'], border=bd)
        for code, name in LANGUAGES.items():
            languages.add_radiobutton(label=name, variable=self.lang_var, value=code, command=lambda: self.set_language(self.lang_var.get()))
        menu.add_cascade(label=t('menu_language'), menu=languages)
        menu.add_checkbutton(label=t('menu_close_tray'), variable=self.tray_var, command=self.toggle_close_tray)
        menu.add_checkbutton(label=t('menu_updates'), variable=self.check_var, command=self.toggle_updates)
        menu.add_checkbutton(label=t('menu_usage_stats'), variable=self.usage_var, command=self.toggle_usage_stats)
        menu.add_separator()
        menu.add_command(label=t('menu_check'), command=self.check_now, state='disabled' if self.manual == 'checking' else 'normal')
        menu.tk_popup(event.x_root, event.y_root)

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
        if self.checklist.window:
            self.checklist.close_window()
        self.tray_hidden = True
        self.root.withdraw()

    def restore_from_tray(self):
        self.tray_hidden = False
        if not any(page.state.get('hidden') for page in self.pages):
            self.root.deiconify()
            self.root.lift()

    def reopen_from_tray(self):
        if self.tray_hidden:
            self.restore_from_tray()

    def tray_menu(self, x, y):
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label=t('menu_restore'), command=self.restore_from_tray)
        menu.add_command(label=t('menu_checklist'), command=self.checklist.open)
        menu.add_separator()
        menu.add_command(label=t('menu_exit'), command=self.exit_from_tray)
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def exit_from_tray(self):
        self.restore_from_tray()
        self.close(force=True)

    def notify_checklist(self, title, body):
        self.balloon = None
        return not self.closing and self.show_tray() and self.tray.notify(title, body)

    def notify_run(self, page, failed):
        """Cửa sổ chung đang ẩn ở khay mà một tool chạy xong / dừng vì lỗi: báo một lần bằng bong bóng của khay."""
        if self.tray_hidden and not self.closing and self.tray:
            self.balloon = page
            self.tray.notify(page.name, t('run_stopped_check' if failed else 'run_finished'))

    def balloon_clicked(self):
        """Bấm vào bong bóng: lời báo của tool thì mở lại cửa sổ chung ở tool đó, lời nhắc thì mở Checklist."""
        page, self.balloon = self.balloon, None
        if page is None:
            return self.checklist.open()
        self.restore_from_tray()
        self.select(page)

    def destroy_tray(self, event):
        if event.widget is self.root:
            self.checklist.close()
            if self.tray:
                self.tray.close()

    # ------------------------------------------------------------ ngôn ngữ chung
    def use_language(self, code):
        _text.set_language(code)
        self.cfg['language'] = code
        self.lang_var.set(code)
        self.news_button.configure(text=t('download'))
        self.cancel.configure(text=t('btn_cancel'))
        self.report_this.configure(text=t('btn_report_this'))

    def set_language(self, code, source=None):
        """Từ menu dưới Arky, hoặc từ tool `source` khi người dùng đổi ngôn ngữ trong tool đó: báo cho các tool còn lại."""
        if code not in LANGUAGES or code == self.cfg['language']:
            return
        self.use_language(code)
        for p in self.pages:
            if p is not source:
                p.send(language=code)
        self.show_news()
        if self.page.ready:
            for p in self.pages:
                p.paint()
        else:
            self.show()

    def toggle_updates(self):
        self.cfg['updates'] = self.check_var.get()
        self.save()
        self.check_updates()

    def toggle_usage_stats(self, ask=None):
        if self.usage_var.get():
            self.usage_var.set(False)
            accepted = (ask or usage_stats.ask_consent)(self.root, self.colors, self.cfg['language'])
            if accepted:
                usage_stats.set_enabled(True, DATA)
                self.usage_var.set(usage_stats.is_enabled(DATA))     # ghi lỗi thì công tắc giữ đúng trạng thái thật
                if self.usage_var.get():
                    for p in self.pages:
                        p.send(usage_stats=True)
        else:
            usage_stats.set_enabled(False, DATA)
            self.usage_var.set(usage_stats.is_enabled(DATA))
            for p in self.pages:
                p.send(usage_stats=False)

    # ------------------------------------------------------------ chọn và mở tool
    def select(self, page):
        if page is self.page:
            return
        if self.page and not self.must_ask(self.page):
            self.back = self.page
        self.page, self.cfg['tool'], self.refused = page, page.key, False
        if page.proc is None and page.note == 'not_open' and not self.must_ask(page):
            page.start()
        self.show()

    def must_ask(self, page):
        return page.key in CLICKERS and page.key not in self.cfg['accepted']

    def open(self, page):
        """Nút Start / I understand."""
        if self.refused:                            # xem lại cảnh báo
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
        """Hiện đúng thứ của tool đang chọn: giao diện của nó, hoặc dòng thông báo khi nó chưa sẵn sàng / đã dừng."""
        page = self.page
        target = page.frame if page.ready else self.notice
        for w in self.content.winfo_children():
            if w is not target:
                w.pack_forget()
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
                if page.failed:                     # dừng vì lỗi: Bắt đầu và Báo lỗi này cạnh nhau, rộng bằng nhau
                    self.again.grid(row=1, column=0, columnspan=1, sticky='ew', padx=self.px(5), pady=(gap, 0))
                    self.report_this.grid(row=1, column=1, sticky='ew', padx=self.px(5), pady=(gap, 0))
                else:
                    self.again.grid(row=1, column=0, columnspan=2, sticky='', padx=0, pady=(gap, 0))
            box = self.notice_text.master
            box.update_idletasks()
            self.notice.configure(width=max(self.cfg['size'][0], self.px(TOOL_SIZE[0]), box.winfo_reqwidth() + 2 * gap),       # màn hình phóng to 200 %: chữ không bị cắt
                                  height=max(self.cfg['size'][1], self.px(TOOL_SIZE[1]), box.winfo_reqheight() + 2 * gap))
        else:
            page.frame.update_idletasks()           # lần sau khung "Starting" to bằng tool, cửa sổ đỡ nhảy cỡ
            self.cfg['size'] = [max(200, page.frame.winfo_reqwidth()), max(200, page.frame.winfo_reqheight())]
            self.notice.configure(width=self.cfg['size'][0], height=self.cfg['size'][1])
        target.pack(fill='both', expand=True)
        self.fit()
        for p in self.pages:
            p.paint()

    def fit(self):
        """Cửa sổ chung theo tool đang chọn: cỡ, co giãn được hay không, ghim, thu gọn (ẩn danh sách tool)."""
        root, s = self.root, self.page.state if self.page.ready else {}
        if s.get('compact'):
            self.menu.pack_forget()
        elif not self.menu.winfo_manager():
            self.menu.pack(side='left', fill='y', before=self.content)
        w, h = s.get('minsize') or (1, 1)
        menu_w = self.menu.winfo_reqwidth() if w > 1 else 0
        # Cỡ nhỏ nhất đặt trước khi co cửa sổ về cỡ tool cần: lần đầu hiện một tool, cửa sổ không co về cỡ tự nhiên
        # của tool rồi nở lại (tool phải xếp lại và vẽ lại hai lần)
        root.minsize(w + menu_w, h)
        root.geometry('')                           # bỏ cỡ người dùng đã kéo ở tool trước
        root.update_idletasks()
        if menu_w and self.menu.winfo_reqwidth() != menu_w:  # danh sách tool vừa đổi bề rộng: đặt lại cho đúng
            root.minsize(w + self.menu.winfo_reqwidth(), h)
        self.allow_resize(s.get('resizable', True))
        root.attributes('-topmost', s.get('topmost', False))
        self.keep_on_screen()

    def allow_resize(self, free):
        """Cho / không cho kéo cỡ và phóng to. Không dùng root.resizable: Tk dựng lại cả cửa sổ, màn hình loé trắng mỗi lần đổi tool."""
        hwnd = user32.GetParent(self.root.winfo_id())
        old = user32.GetWindowLongW(hwnd, -16)                      # GWL_STYLE
        new = old | 0x50000 if free else old & ~0x50000             # WS_THICKFRAME | WS_MAXIMIZEBOX
        if new != old:
            user32.SetWindowLongW(hwnd, -16, new)
            user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x37)

    def keep_on_screen(self):
        """Đổi sang tool rộng hơn mà cửa sổ tràn khỏi màn hình thì đẩy vào trong."""
        self.root.update_idletasks()
        x, y, w, h = self.root.winfo_x(), self.root.winfo_y(), self.root.winfo_reqwidth(), self.root.winfo_reqheight()
        area = work_area(x + self.px(60), y + self.px(15))
        if area and self.root.state() == 'normal':
            new = max(area[0], min(x, area[2] - w - self.px(16))), max(area[1], min(y, area[3] - h - self.px(40)))
            if new[0] < x or new[1] < y:
                self.root.geometry('+{}+{}'.format(min(x, new[0]), min(y, new[1])))

    # ------------------------------------------------------------ tin của các tool
    def poll(self):
        self.poll_job = self.root.after(50, self.poll)
        if self.tray:
            self.tray.poll()
            if not self.tray.window:
                return
        while not self.updates.empty():
            got = self.updates.get()
            if isinstance(got, tuple):              # ('manual', tag): người dùng bấm Kiểm tra bản cập nhật
                self.got_manual(got[1])
            else:
                self.got_latest(got)
        while not self.inbox.empty():
            page, proc, message = self.inbox.get()
            if proc is not page.proc:
                continue                            # tin muộn của lần chạy trước
            if message is None:
                if self.tool_ended(page, proc.returncode):
                    return
            else:
                self.tool_said(page, message)
            self.arky_mood()                        # tool vừa dừng vì lỗi / mở lại

    def tool_said(self, page, message):
        if message.pop('stay', False):
            self.closing = False
        was_busy, before = page.state.get('busy'), (page.state.get('status') or [None])[0]
        page.state.update(message)
        if was_busy and message.get('busy') is False:
            self.run_ended(page, before)
        if 'theme' in message and message['theme'] != self.cfg['theme']:
            new_theme = message['theme']

            def _swap_theme():
                self.apply_theme(new_theme)
                for p in self.pages:
                    if p is not page:
                        p.send(theme=new_theme)
            from ui_style import theme_transition
            theme_transition(self.root, _swap_theme)
        if 'language' in message:
            self.set_language(message['language'], page)
        for key in self.synced(page):
            # Đổi, hoặc lần đầu một tool báo khi cửa sổ chung chưa biết (None): lấy theo, lưu, báo cho các tool cùng nhóm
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
        if {'busy', 'ready'} & set(message):
            self.tell_busy()
        if 'ready' in message:
            if page is self.page:
                self.show()
            if page.state.get('theme') != self.cfg['theme']:        # đã đổi màu trong lúc tool này đang mở
                page.send(theme=self.cfg['theme'])
            for key in self.synced(page):
                if key in page.state and self.cfg[key] is not None and bool(page.state[key]) != self.cfg[key]:
                    page.send(**{key: self.cfg[key]})
        elif page is self.page and page.ready and {'compact', 'resizable', 'minsize', 'topmost'} & set(message):
            self.fit()
        page.paint()

    @staticmethod
    def synced(page):
        """Các nút chung (SYNCED) của nhóm có tool này."""
        return [key for key, group in SYNCED.items() if group is None or page.key in group]

    def run_ended(self, page, before):
        """Tool vừa chạy xong. Màu trạng thái cuối: 'bad' = dừng vì lỗi, 'ok' = xong, 'warn' = người dùng tự dừng (Auto Repeat
        Battle, Idle Forge). Secret Shop báo xong cả khi người dùng tự dừng, nhưng ngay trước đó là 'Đang dừng' (màu 'warn'):
        người dùng đang ở máy, không báo."""
        after = (page.state.get('status') or [None])[0]
        if after == 'bad' or (after == 'ok' and before != 'warn'):
            self.notify_run(page, after == 'bad')

    def tell_busy(self):
        """Hai tool cùng tự bấm vào game sẽ loạn: báo cho mỗi tool biết tool khác đang chạy."""
        for page in self.pages:
            page.send(blocked=next((p.name for p in self.pages if p is not page and p.state.get('busy')), None))

    def tool_ended(self, page, code):
        """Trả về True nếu cửa sổ chung đã đóng."""
        was_ready, was_hidden, was_busy = page.ready, page.state.get('hidden'), page.state.get('busy')
        page.code = code
        if code and was_busy and not self.closing:  # tool thoát vì lỗi giữa lúc đang chạy
            self.notify_run(page, True)
        if code:
            page.ended('error')
        elif was_ready:
            page.ended('closed')
        else:
            page.ended('own_window')
        self.tell_busy()
        if self.closing:
            return self.close_next()
        if was_hidden and not self.tray_hidden:
            self.root.deiconify()
        if page is self.page:
            self.show()
        page.paint()
        return False

    # ------------------------------------------------------------ báo lỗi, góp ý (shared/report.py)
    def open_report(self, kind, error=None):
        """Cửa sổ Báo lỗi (kind 'bug') / Góp ý ('idea') cho tool đang chọn (nút Báo lỗi này), dùng được cả khi
        tool đó không mở được: cửa sổ chung chỉ đọc log của nó. Màu và ngôn ngữ của cửa sổ chung."""
        return report.open_report(self.root, kind, self.report_ctx(self.page), self.colors, self.cfg['language'], error=error)

    def report_ctx(self, page):
        """ctx của report.py cho tool `page`, hoặc cho chính cửa sổ chung ('Arkysuite', khoá 'hub') khi page là None. Không hỏi
        mạng: bản mới nhất là kết quả đã lưu. make_file chạy ở luồng riêng nên chỉ dùng tên file, không đụng tới Tk."""
        key, folder = page.key if page else 'hub', LOGS
        names = ([page.key + '.log', page.key + '.prev.log'] if page
                 else [p.key + ext for p in self.pages for ext in ('.log', '.prev.log')]) + ['hub.log']

        def make_file(pictures):
            return [('logs/' + n, os.path.join(folder, n), True) for n in names if os.path.isfile(os.path.join(folder, n))]
        return {'tool': page.name if page else TITLE, 'key': key, 'version': VERSION, 'data': DATA,
                'details': self.report_details,
                'last_error': lambda: self.tool_error(page) if page else self.crash,
                'log_tail': lambda: log_tail(os.path.join(folder, key + '.log')),
                'make_file': make_file, 'pictures': None, 'busy': lambda: False, 'latest': lambda: self.cfg['latest']}

    def report_details(self):
        """Thông tin kỹ thuật (tiếng Anh) cho báo lỗi: mỗi tool đang mở hay không, mã thoát của lần chạy trước."""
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
        """Lỗi của tool vừa dừng vì lỗi: cuối log của nó, từ dòng Traceback cuối cùng nếu có; '' nếu tool không dừng vì lỗi."""
        if page is None or not page.failed:
            return ''
        text = log_tail(os.path.join(LOGS, page.key + '.log'))
        text = text[max(0, text.rfind('Traceback (most recent call last)')):].strip()
        lines = text.splitlines()
        if len(lines) > 1 and lines[0].startswith('Traceback'):    # dòng lỗi lên đầu: ô thông tin kỹ thuật chỉ hiện dòng đầu
            return '\n'.join([lines[-1]] + lines[1:-1])
        return text

    def crashed(self, kind, value, tb):
        """Lỗi bất ngờ của chính cửa sổ chung (root.report_callback_exception; sys.excepthook qua excepthook): ghi vào
        logs/hub.log (và ra cửa sổ dòng lệnh nếu có, như trước), rồi mời báo lỗi một lần mỗi lần chạy. Không mời khi một tool
        đang chạy (không bật hộp thoại đè lên game; lần mời vẫn còn). Không bao giờ gây thêm lỗi."""
        text = ''.join(traceback.format_exception(kind, value, tb))
        self.crash = text.strip()
        log_error(text)
        try:
            if sys.stderr:
                sys.stderr.write(text)
            if not any(p.state.get('busy') for p in self.pages):
                report.ask_after_error(self.root, self.report_ctx(None), PALETTES[self.cfg['theme']], self.cfg['language'],
                                       ''.join(traceback.format_exception_only(kind, value)).strip())
        except Exception:                           # cửa sổ chung đang đóng / dựng dở: đã ghi lại là đủ
            log_error(traceback.format_exc())

    def excepthook(self, kind, value, tb):
        """sys.excepthook (main): lỗi thoát ra ngoài vòng chờ của Tk, sau đó chương trình tắt. Như crashed, rồi chờ người dùng
        đóng cửa sổ Báo lỗi nếu vừa mở nó. Ctrl+C khi chạy từ dòng lệnh không phải lỗi."""
        if issubclass(kind, KeyboardInterrupt):
            return sys.__excepthook__(kind, value, tb)
        self.crashed(kind, value, tb)
        win = report.window('hub')
        if win is not None:
            try:
                win.wait_window()
            except tk.TclError:
                pass

    # ------------------------------------------------------------ đóng
    def close(self, force=False):
        """Đóng từng tool một (tool có thể hỏi lại, hoặc cần làm xong việc dở), xong hết mới đóng cửa sổ chung.
        Khi bật "Đóng xuống khay hệ thống" và bấm X (force=False): ẩn xuống khay thay vì thoát."""
        if not force and not self.closing and self.cfg.get('close_to_tray'):
            self.hide_to_tray()
            return
        if self.closing:
            busy = next(p for p in self.pages if p.proc)
            if messagebox.askyesno(TITLE, t('still_finishing', name=busy.name), parent=self.root) and busy.proc:
                busy.proc.kill()
            return
        self.closing = True
        self.close_next()

    def close_next(self):
        page = next((p for p in self.pages if p.proc), None)
        if page:
            if page.state.get('busy'):              # sắp hỏi lại, hoặc cần làm xong việc dở: cho người dùng thấy tool nào
                self.select(page)
            if page.state.get('loading') and not page.ready:
                page.proc.kill()                    # chưa có giao diện để nhận lệnh đóng
            else:
                page.send(close=True)
            return False
        if self.root.state() == 'normal':
            self.cfg['pos'] = [self.root.winfo_x(), self.root.winfo_y()]
        self.save()
        self.root.after_cancel(self.poll_job)
        self.root.destroy()
        return True

    def save(self):
        os.makedirs(os.path.dirname(self.settings_path), exist_ok=True)
        with open(self.settings_path, 'w', encoding='utf-8') as f:
            json.dump(self.cfg, f, indent=1)


def run_script(script, args):
    """Bản .exe: `Arkysuite.exe --run <file> ...` chạy một tool như `python <file> ...` (file .exe thay cho Python)."""
    if script not in SCRIPTS:
        return 2
    path, folder = os.path.join(HERE, script), script.split('/')[0]
    os.environ['ARKYSUITE_DATA'] = os.path.join(DATA, folder)
    for name, fd in (('stdout', 1), ('stderr', 2)):         # chương trình không có cửa sổ dòng lệnh: nối lại đầu ra với nơi đã mở nó
        try:
            setattr(sys, name, open(fd, 'w', encoding='utf-8', errors='replace', buffering=1, closefd=False))
        except OSError:
            setattr(sys, name, open(os.devnull, 'w', encoding='utf-8'))
    sys.argv, sys.path[:0] = [path, *args], [os.path.dirname(path)]
    try:
        # như runpy.run_path, nhưng dùng bản dịch sẵn trong __pycache__ (Arkysuite.spec) nếu khớp với file .py: mở tool
        # khỏi dịch lại mã (bản .exe không ghi được .pyc)
        import importlib.machinery
        code = importlib.machinery.SourceFileLoader('__main__', path).get_code('__main__')
        runpy._run_module_code(code, None, '__main__', pkg_name='', script_name=path)
    except SystemExit as e:
        if isinstance(e.code, str):
            print(e.code, file=sys.stderr)
        return e.code if isinstance(e.code, int) else int(e.code is not None)
    except BaseException:
        traceback.print_exc()
        return 1
    return 0


def main():
    if FROZEN and sys.argv[1:2] == ['--run']:
        return run_script(sys.argv[2], sys.argv[3:])
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)          # phải giống các tool, nếu không Windows không cho ghép
    except (OSError, AttributeError):
        pass
    mutex = single_instance('Local\\E7Tools', TITLE)        # chỉ một cửa sổ chung (hub_link.single_instance)
    if not mutex:
        reopen()
        return 0
    root = tk.Tk()
    try:
        hub = Hub(root)
    except Exception:
        log_error(traceback.format_exc())           # bản .exe không có cửa sổ dòng lệnh: lỗi lúc dựng cửa sổ chung chỉ còn ở đây
        raise
    sys.excepthook = hub.excepthook                 # lỗi thoát ra ngoài Tk: ghi vào logs/hub.log, mời báo lỗi
    root.mainloop()
    return 0


if __name__ == '__main__':
    sys.exit(main())
