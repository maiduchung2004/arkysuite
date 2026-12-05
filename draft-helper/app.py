"""Giao diện Draft Helper: cùng kiểu với các tool Epic Seven khác (ui_style.py). Chữ trên giao diện là tiếng Anh.

    pythonw app.py                          # theo dõi cửa sổ game
    python app.py --video tran.mp4 --speed 4    # chạy thử trên video quay toàn màn hình game

Tab Draft: bàn draft + gợi ý. Có trận thì bàn chạy theo game; không có trận thì tự điền để thử. Bấm vào thẻ để sửa.
Tab My heroes: tướng mình có (owned.txt). Tab My record: thành tích của mình từ lịch sử đấu chính thức. Tab Data: tải trận
mới và học lại, chạy ở tiến trình riêng; tự chạy khi lần trước đã quá AUTO_DAYS ngày. Bấm chuột phải vào một tướng ở bất cứ đâu để xem chi tiết.
"""
import argparse
import ctypes
import datetime
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
import traceback
import winsound
from tkinter import messagebox, ttk

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared'))     # phần dùng chung của các tool
import advisor
import art
import record
import stove
import watch
from hub_link import TOOL_SIZE, EmbeddedRoot
from tracker import GUARD, SIDES, Draft
from ui_style import PALETTES, THEME_ICON, Expander, IconBar, Skin, dark_title_bar, mix, on_screen
from widgets import BOARD_W, FONT, Board, HeroDetails, HeroGrid, HeroTable, Pairs, Pictures, Suggestions, Tip

APP_TITLE = 'Draft Helper'
HERE = os.path.dirname(os.path.abspath(__file__))
LOGS = os.path.join(art.DATA, 'logs')
SETTINGS = os.path.join(art.DATA, 'settings.json')
TURN_SOUND = os.path.join(HERE, 'assets', 'turn.wav')
DEFAULTS = {'theme': 'dark', 'topmost': True, 'compact': False, 'sound': True, 'auto_update': False, 'players': 1000, 'pos': None, 'account': None}
UPDATE_STATE = os.path.join(art.DATA, 'data', 'update.json')
AUTO_DAYS, RESUME_DAYS = 3, 7       # tự cập nhật khi lần trước quá chừng này ngày; lần dở dang cũ hơn chừng này thì làm lại từ đầu
AUTO_FIRST, AUTO_NEXT = 60_000, 1_800_000           # mili giây: lần xét đầu sau khi mở tool, và giữa các lần sau
STAGES = {'my_turn': ('accent', 'Your turn'), 'opp_turn': ('muted', "Opponent's turn"), 'ban': ('warn', 'Final ban'),
          'ready': ('ok', 'Draft finished')}
STATUS = {'loading': ('muted', 'Loading'), 'no_game': ('muted', 'Waiting for the game'), 'hidden': ('warn', 'Game minimized'),
          'bad_size': ('warn', 'Game window too narrow'), 'ok': ('ok', 'Watching'), 'video': ('accent', 'Video'),
          'ended': ('muted', 'Video ended'), 'error': ('bad', 'Error')}
PLAYERS = {'300 players, about 15 minutes': 300, '1000 players, about 40 minutes': 1000, '2000 players, about 80 minutes': 2000}
HELP = '''Picked / Banned: how often strong players pick or ban this hero in this exact situation (estimate).

Win: change in the chance to win, in percentage points, compared with the average choice here. Values above +10 are usually one third to one half too high.

Ban risk: how often this hero is banned at the end when it can be banned. The third card cannot be banned.

Matches: number of recorded matches with this hero. Trust small numbers less.

Second line: the win rate of this hero with an ally or against an opponent, and the number of matches.

Both picks of this turn together: pairs that strong players take in one turn. The hero that is banned more often goes to the third card when that card is part of the turn.

Right-click any hero for gear sets, artifacts, allies and counters.

The numbers come from other players' matches. They do not know your gear, speed or artifacts.'''


# ---------------------------------------------------------------- cài đặt
def load_settings(path=SETTINGS):
    """Giá trị sai kiểu hoặc lạ thì dùng mặc định."""
    try:
        with open(path, encoding='utf-8') as f:
            got = json.load(f)
    except (OSError, ValueError):
        got = {}
    got = got if isinstance(got, dict) else {}
    pos, account = got.get('pos'), got.get('account')
    good = {'theme': got.get('theme') in PALETTES.keys(), 'topmost': type(got.get('topmost')) is bool,
            'compact': type(got.get('compact')) is bool, 'sound': type(got.get('sound')) is bool,
            'auto_update': type(got.get('auto_update')) is bool, 'players': got.get('players') in PLAYERS.values(),
            'pos': isinstance(pos, list) and len(pos) == 2 and all(type(x) is int for x in pos),
            'account': isinstance(account, dict) and type(account.get('no')) is int and type(account.get('name')) is str
            and account.get('world') in record.SERVERS.values()}
    return {k: got[k] if good[k] else v for k, v in DEFAULTS.items()}


def save_settings(cfg, path=SETTINGS):
    with open(path + '.part', 'w', encoding='utf-8') as f:
        json.dump(cfg, f, indent=1)
    os.replace(path + '.part', path)


def load_update(path=UPDATE_STATE):
    """Tiến độ cập nhật dữ liệu: finished = lần xong gần nhất; since = mốc --since của lần đang dở, None nếu không dở."""
    try:
        with open(path, encoding='utf-8') as f:
            got = json.load(f)
        return {k: datetime.datetime.fromisoformat(got[k]) if got[k] else None for k in ('since', 'finished')}
    except (OSError, ValueError, KeyError, TypeError):
        return {'since': None, 'finished': None}


def save_update(state, path=UPDATE_STATE):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.part', 'w', encoding='utf-8') as f:
        json.dump({k: v and v.isoformat(timespec='seconds') for k, v in state.items()}, f)
    os.replace(path + '.part', path)


def update_due(state, now):
    return state['finished'] is None or now - state['finished'] > datetime.timedelta(days=AUTO_DAYS)


def update_since(state, now):
    """Làm tiếp lần đang dở, trừ khi nó đã quá cũ."""
    since = state['since']
    if since and now - since < datetime.timedelta(days=RESUME_DAYS):
        return since
    return now - datetime.timedelta(hours=stove.REFRESH_HOURS)


def day_text(iso):
    return datetime.date.fromisoformat(str(iso)).strftime('%d %b %Y').lstrip('0')


def log_error(text):
    os.makedirs(LOGS, exist_ok=True)
    with open(os.path.join(LOGS, 'app_error.log'), 'a', encoding='utf-8') as f:
        f.write(f'--- {datetime.datetime.now():%Y-%m-%d %H:%M:%S}\n{text}\n')


# ---------------------------------------------------------------- chạy nền
class Watcher(threading.Thread):
    """Đọc màn hình game (hoặc video) ở luồng riêng. `rec` có sau khi dựng xong ảnh mẫu."""

    def __init__(self, out, post, video=None, speed=1.0):
        super().__init__(daemon=True)
        self.out, self.post, self.video, self.speed = out, post, video, speed
        self.rec, self.stopping = None, threading.Event()

    def run(self):
        try:
            rec = watch.Recorder(self.out, log=lambda text: None)
            self.rec = rec
            try:
                if self.video:
                    self.post('status', ('video', os.path.basename(self.video)))
                    watch.watch_video(rec, self.video, self.stopping, self.speed)
                    self.post('status', ('ended', os.path.basename(self.video)))
                else:
                    watch.watch_game(rec, lambda code, text: self.post('status', (code, text)), self.stopping)
            finally:
                rec.close()
        except Exception as e:
            log_error(traceback.format_exc())
            self.post('status', ('error', f'{e} (details: logs/app_error.log)'))

    @property
    def draft(self):
        return self.rec.tracker.draft if self.rec else None


class Updater(threading.Thread):
    """Tải ảnh tướng, thu thập trận, học lại: ba tiến trình lần lượt, ưu tiên thấp để không làm giật game."""

    def __init__(self, post, players, since, auto=False):
        super().__init__(daemon=True)
        self.post, self.players, self.auto = post, players, auto
        self.proc, self.stopped = None, False
        self.steps = [('Getting hero names and pictures', ['art.py'], 0, 3),
                      ('Collecting matches', ['stove.py', '--players', str(players), '--since', since.isoformat(timespec='seconds')], 3, 92),
                      ('Learning from the matches', ['train.py'], 92, 100)]

    def progress(self, line, low, high):
        """Phần trăm chung suy từ một dòng của stove.py, None nếu dòng không nói tiến độ."""
        m = re.match(r'(\d+) players, \d+ matches', line)
        return low + (high - low) * min(1, int(m.group(1)) / self.players) if m else None

    def run(self):
        frozen = getattr(sys, 'frozen', False)
        python = [sys.executable, '--run'] if frozen else [os.path.join(os.path.dirname(sys.executable), 'python.exe'), '-u']
        try:
            for text, command, low, high in self.steps:
                if self.stopped:
                    break
                self.post('update', (low, text))
                self.proc = subprocess.Popen([*python, ('draft-helper/' if frozen else '') + command[0], *command[1:]], cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                             text=True, encoding='utf-8', errors='replace',
                                             creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS)
                if self.stopped:
                    self.proc.kill()
                with self.proc:
                    for line in self.proc.stdout:
                        self.post('update', (self.progress(line, low, high), line.rstrip()))
                if self.proc.returncode and not self.stopped:
                    raise RuntimeError(f'{text}: failed, see the last lines above. The previous data still works.')
            self.post('updated', (not self.stopped, 'Stopped. The next update continues from here.' if self.stopped else 'Done.'))
        except Exception as e:
            self.post('updated', (False, str(e)))

    def stop(self):
        self.stopped = True
        if self.proc and self.proc.poll() is None:
            self.proc.kill()


# ---------------------------------------------------------------- cửa sổ chọn tướng
class Picker(tk.Toplevel):
    """Chọn tướng cho một ô của bàn draft. choose(giá trị): code, None = xoá ô, 'ban' = đánh dấu bị ban."""

    def __init__(self, app, title, heroes, choose, can_clear, can_ban):
        super().__init__(app.root)
        self.withdraw()
        self.title(title)
        self.resizable(False, False)
        self.transient(app.root)
        self.attributes('-topmost', app.cfg['topmost'])
        self.choose = choose
        px = app.skin.px
        box = ttk.Frame(self, style='CardInner.TFrame', padding=px(10))
        box.pack(fill='both', expand=True)
        self.grid_ = HeroGrid(box, app.pictures, px, heroes, self._done, app.show_hero, columns=6, rows=4)
        self.grid_.pack(fill='both', expand=True)
        if can_clear:
            ttk.Button(self.grid_.bar, text='Clear', style='Card.TButton', command=lambda: self._done(None)).pack(side='right')
        if can_ban:
            ttk.Button(self.grid_.bar, text='Mark as banned', style='Card.TButton',
                       command=lambda: self._done('ban')).pack(side='right', padx=px(6))
        self.grid_.draw(app.palette())
        self.configure(bg=app.palette()['card'])
        self.bind('<Escape>', lambda e: self.destroy())
        self.update_idletasks()
        self.geometry(f'+{app.root.winfo_rootx() + px(40)}+{app.root.winfo_rooty() + px(90)}')
        dark_title_bar(self, app.cfg['theme'] == 'dark')
        self.deiconify()
        self.grid_.entry.focus_force()

    def _done(self, value):
        self.destroy()
        self.choose(value)


class HeroWindow(tk.Toplevel):
    """Thẻ chi tiết một tướng; mở tướng khác thì vẽ lại trong cùng cửa sổ."""

    def __init__(self, app):
        super().__init__(app.root)
        self.withdraw()
        self.resizable(False, False)
        self.transient(app.root)
        self.app, self.hero = app, None
        px = app.skin.px
        box = ttk.Frame(self, style='CardInner.TFrame', padding=px(12))
        box.pack(fill='both', expand=True)
        self.details = HeroDetails(box, app.pictures, px, self.show)
        self.details.pack()
        self.bind('<Escape>', lambda e: self.destroy())
        self.update_idletasks()
        self.geometry('+{}+{}'.format(*self._beside()))

    def _beside(self):
        """Bên phải cửa sổ chính, không đủ chỗ thì bên trái, không nữa thì đè lên."""
        root, gap, width = self.app.root, self.app.skin.px(16), self.winfo_reqwidth()
        for x in (root.winfo_rootx() + root.winfo_width() + gap, root.winfo_x() - width - gap):
            if on_screen((x, root.winfo_y())) and on_screen((x + width - 101, root.winfo_y())):
                return x, root.winfo_y()
        return root.winfo_rootx() + gap, root.winfo_y() + 3 * gap

    def show(self, hero):
        app, self.hero = self.app, hero
        name, colors = app.names.get(hero, hero), app.palette()
        self.title(name)
        self.configure(bg=colors['card'])
        self.attributes('-topmost', app.cfg['topmost'])
        self.details.render(hero, name, app.adviser and app.adviser.details(hero), app.names, app.items, colors)
        dark_title_bar(self, app.cfg['theme'] == 'dark')
        self.deiconify()
        self.lift()


# ---------------------------------------------------------------- cửa sổ chính
class App:
    def __init__(self, root, video=None, speed=1.0, out=watch.OUT, settings=SETTINGS, owned=advisor.OWNED, record_db=record.DB,
                 update_state=UPDATE_STATE, start=True):
        self.root, self.settings_path, self.owned_path = root, settings, owned
        self.record_db, self.update_state = record_db, update_state
        self.cfg = load_settings(settings)
        self.hub = root if isinstance(root, EmbeddedRoot) else None       # đang nằm trong cửa sổ chung Arkysuite
        if self.hub:
            self.cfg['theme'], self.hub.on_theme = self.hub.theme, self.set_theme
        self.msgs = queue.Queue()
        self.make_watcher = lambda: Watcher(out, self.post, video, speed)
        self.watcher, self.updater, self.picker, self.hero_win = None, None, None, None
        self.kind, self.heard = None, None          # loại gợi ý đang hiện; lượt đã báo bằng âm thanh
        self.record_fresh, self.record_busy, self.season = False, False, None
        self.warm_job, self.auto_job, self.auto_off = None, None, False     # auto_off: người dùng đã bấm Stop trong lần mở này
        self.status, self.shown, self.save_job = ('loading', ''), None, None
        self.board_draft = self.empty_board()
        root.title(APP_TITLE)
        root.resizable(False, False)
        if on_screen(self.cfg['pos']):
            root.geometry('+{}+{}'.format(*self.cfg['pos']))
        self.style = ttk.Style(root)
        self.style.theme_use('clam')
        self.skin = Skin(root, self.style)
        self.skin.apply(self.palette())
        self.pictures = Pictures(root)
        self.names, self.items = art.hero_names() if os.path.exists(art.HEROES) else {}, art.item_names()
        self.owned = self.read_owned()
        self.adviser = self.load_adviser()
        self.build()
        self.apply_theme()
        root.protocol('WM_DELETE_WINDOW', self.close)
        if start:
            self.warm_job = root.after(100, self.warm_icons)
            self.start_watcher()
            if not video:
                self.auto_job = root.after(AUTO_FIRST, self.auto_check)
        self.poll()

    def post(self, kind, data):
        self.msgs.put((kind, data))

    def palette(self):
        return PALETTES[self.cfg['theme']]

    # ------------------------------------------------------------ dữ liệu
    @staticmethod
    def empty_board():
        d = Draft(0)
        d.correct('first_pick', 'me')
        return d

    def heroes(self):
        """[(code, tên)] theo tên, bỏ bản cốt truyện trùng tên."""
        latest = {name: code for code, name in sorted(self.names.items())}
        return sorted(((code, name) for name, code in latest.items()), key=lambda x: x[1].lower())

    def read_owned(self):
        try:
            return set(advisor.read_owned(self.names, self.owned_path) or ())
        except ValueError as e:
            kept = self.owned_path.replace('.txt', '_unreadable.txt')
            os.replace(self.owned_path, kept)
            messagebox.showwarning(APP_TITLE, f'Your hero list could not be read ({e}).\nIt was kept as {os.path.basename(kept)}. '
                                              'Please tick your heroes again in My heroes.')
            return set()

    def load_adviser(self):
        return advisor.Advisor(owned=self.owned) if os.path.exists(advisor.MODEL) else None

    def start_watcher(self):
        self.status = ('loading', 'Preparing the hero pictures')
        self.watcher = self.make_watcher()
        self.watcher.start()

    # ------------------------------------------------------------ dựng giao diện
    def build(self):
        px = self.skin.px
        main = ttk.Frame(self.root, padding=(px(12), px(8), px(12), px(10)))
        main.pack(fill='both', expand=True)
        head = ttk.Frame(main)
        head.pack(fill='x', pady=(0, px(4)))
        self.pill = ttk.Label(head, style='muted.Pill.TLabel')
        self.pill.pack(side='left')
        self.detail = ttk.Label(head, style='Muted.TLabel', wraplength=px(330))
        self.detail.pack(side='left', padx=px(8))
        # 4 nút cố định góc trên bên phải, giống mọi tool của Arkysuite: âm báo, ghim, thu gọn / hiện đủ, màu nền
        self.icons = IconBar(head, self.skin, {'sound': self.toggle_sound, 'pin': self.toggle_topmost,
                                               'size': self.toggle_compact, 'theme': self.toggle_theme},
                             {'sound': 'Play a sound when it is your turn', 'pin': 'Keep this window above the game',
                              'size': 'Show only the suggestions / show everything', 'theme': 'Light or dark'})
        self.icons.frame.pack(side='right')
        self.tabs = ttk.Notebook(main, takefocus=False)
        self.tabs.pack(fill='both', expand=True)
        tabs = [ttk.Frame(self.tabs, padding=(0, px(8), 0, 0)) for _ in range(4)]
        self.tab_draft, self.tab_heroes, self.tab_record, self.tab_data = tabs
        for tab, text in zip(tabs, ('Draft', 'My heroes', 'My record', 'Data')):
            self.tabs.add(tab, text=text)
        self.build_draft(px)
        self.build_heroes(px)
        self.build_record(px)
        self.build_data(px)
        self.tabs.bind('<<NotebookTabChanged>>', self.tab_changed)

    def card(self, parent, title, **pack):
        """Khung bo góc có dòng tiêu đề. Trả về (khung, dòng tiêu đề, nhãn tiêu đề, phần thân)."""
        px = self.skin.px
        frame = ttk.Frame(parent, style='Card.TFrame', padding=(px(12), px(8), px(12), px(10)))
        frame.pack(fill='both', **pack)
        head = ttk.Frame(frame, style='CardInner.TFrame')
        head.pack(fill='x', pady=(0, px(6)))
        label = ttk.Label(head, text=title, style='Section.TLabel')
        label.pack(side='left')
        body = ttk.Frame(frame, style='CardInner.TFrame')
        body.pack(fill='both', expand=True)
        return frame, head, label, body

    def build_draft(self, px):
        # Hai cột: bên trái bàn draft và dưới nó ba cặp tướng của lượt chọn hai tướng, bên phải gợi ý
        self.draft_left = ttk.Frame(self.tab_draft)
        self.draft_left.pack(side='left', fill='y')
        self.board_card, head, _, body = self.card(self.draft_left, 'Draft')
        self.clear_btn = ttk.Button(head, text='Clear', style='Card.TButton', command=self.clear_board)
        self.clear_btn.pack(side='right')
        self.first_btn = ttk.Button(head, style='Card.TButton', command=self.swap_first)
        self.first_btn.pack(side='right', padx=px(6))
        Tip(self.first_btn, 'Click to change who picks first')
        self.board = Board(body, self.pictures, px, self.names, self.edit, lambda key: self.show_hero(self.hero_at(key)))
        self.board.pack()
        body = self.card(self.draft_left, 'Both picks of this turn together', expand=True, pady=(px(8), 0))[3]
        self.pairs = Pairs(body, self.pictures, px, self.adviser, self.take, self.show_hero)
        self.pairs.pack()
        self.advice_card, head, self.advice_title, body = self.card(self.tab_draft, '', side='left', expand=True,
                                                                    padx=(px(8), 0))
        self.help_btn = ttk.Button(head, image=self.skin.images['info'], style='Info.TButton', cursor='hand2',
                                   command=lambda: messagebox.showinfo('What the numbers mean', HELP, parent=self.root))
        self.help_btn.pack(side='left', padx=px(5))
        ttk.Label(head, text='Right-click a hero for details', style='CardMuted.TLabel').pack(side='right')
        self.advice = Suggestions(body, self.pictures, px, self.adviser, self.take, self.show_hero)
        self.advice.pack()

    def build_heroes(self, px):
        _, head, self.owned_label, body = self.card(self.tab_heroes, '', expand=True)
        for text, on in (('Untick all', False), ('Tick all', True)):
            ttk.Button(head, text=text, style='Card.TButton', command=lambda on=on: self.own_all(on)).pack(side='right', padx=(px(6), 0))
        self.hero_grid = HeroGrid(body, self.pictures, px, self.heroes(), self.toggle_owned, self.show_hero,
                                  lambda code: code in self.owned, rows=5, columns=13, lazy=True)
        self.hero_grid.pack(fill='both', expand=True)

    def build_record(self, px):
        _, _, _, body = self.card(self.tab_record, 'My account')
        row = ttk.Frame(body, style='CardInner.TFrame')
        row.pack(fill='x')
        self.account_box = ttk.Entry(row, width=36)
        self.account_box.pack(side='left')
        self.account_box.bind('<Return>', lambda e: self.load_record())
        self.server_box = ttk.Combobox(row, values=list(record.SERVERS), state='readonly', width=9, style='Card.TCombobox')
        self.server_box.bind('<<ComboboxSelected>>', lambda e: self.server_box.selection_clear())
        self.server_box.pack(side='left', padx=px(8))
        self.record_btn = ttk.Button(row, text='Load', style='Accent.TButton', command=self.load_record)
        self.record_btn.pack(side='left')
        ttk.Label(body, text='Your player name, your account number, or the address of your record page on epic7.onstove.com/gg',
                  style='CardMuted.TLabel').pack(anchor='w', pady=(px(6), 0))
        self.record_label = ttk.Label(body, style='Card.TLabel', justify='left', wraplength=px(BOARD_W))
        self.record_label.pack(anchor='w', pady=(px(6), 0))
        account = self.cfg['account']
        self.server_box.set(next(k for k, v in record.SERVERS.items() if v == (account or {}).get('world', 'world_steam')))
        if account:
            self.account_box.insert(0, account['name'])
        _, _, _, body = self.card(self.tab_record, 'Results', expand=True, pady=(px(8), 0))
        row = ttk.Frame(body, style='CardInner.TFrame')
        row.pack(fill='x', pady=(0, px(8)))
        self.record_stats = {}
        for n, (key, text) in enumerate((('all', 'All matches'), ('first', 'When you pick first'), ('second', 'When you pick second'))):
            row.columnconfigure(n, weight=1, uniform='stats')
            ttk.Label(row, text=text, style='CardMuted.TLabel').grid(row=0, column=n, sticky='w')
            self.record_stats[key] = ttk.Label(row, style='Big.TLabel')
            self.record_stats[key].grid(row=1, column=n, sticky='w')
        row = ttk.Frame(body, style='CardInner.TFrame')
        row.pack(fill='both', expand=True)
        self.my_table = HeroTable(row, self.pictures, px, self.names, self.show_hero,
                                  (('Picked', 42), ('Banned', 48), ('Win', 36)), 512, 300)
        self.my_table.pack(side='left', fill='y')
        self.opp_table = HeroTable(row, self.pictures, px, self.names, self.show_hero,
                                   (('Met', 36), ('You won', 52)), 512, 300)
        self.opp_table.pack(side='right', fill='y')

    def build_data(self, px):
        _, _, _, body = self.card(self.tab_data, 'Match data', expand=True)
        self.data_label = ttk.Label(body, style='Card.TLabel', justify='left')
        self.data_label.pack(anchor='w')
        ttk.Label(body, style='CardMuted.TLabel', justify='left', wraplength=px(BOARD_W),
                  text='New matches come from the official match history. You can keep playing while it runs. '
                       'If it is stopped, the next update continues from there.').pack(anchor='w', pady=(px(4), px(6)))
        self.auto_var = tk.BooleanVar(self.root, self.cfg['auto_update'])
        ttk.Checkbutton(body, text=f'Update by itself when the last update is more than {AUTO_DAYS} days old', variable=self.auto_var,
                        style='Switch.TCheckbutton', command=self.toggle_auto).pack(anchor='w', pady=(0, px(8)))
        row = ttk.Frame(body, style='CardInner.TFrame')
        row.pack(fill='x')
        self.update_btn = ttk.Button(row, text='Update data', style='Accent.TButton', command=self.toggle_update)
        self.update_btn.pack(side='left')
        ttk.Button(row, text='Open recorded drafts', style='Card.TButton', command=self.open_drafts).pack(side='right')
        self.update_label = ttk.Label(body, style='CardMuted.TLabel')
        self.update_label.pack(anchor='w', pady=(px(6), 0))
        # Thanh tiến độ + nhật ký: chỉ hiện khi đang cập nhật (start_update / update_finished)
        self.update_view = ttk.Frame(body, style='CardInner.TFrame')
        self.bar = ttk.Progressbar(self.update_view, style='Run.Horizontal.TProgressbar', maximum=100)
        self.bar.pack(fill='x', pady=(px(6), px(4)))
        self.log_box = tk.Text(self.update_view, height=10, width=10, state='disabled', relief='flat', font=('Consolas', 9),
                               wrap='word', padx=px(6), pady=px(4))
        self.log_box.pack(fill='both', expand=True, pady=(px(6), 0))
        # Nâng cao: số người chơi lấy trận (mặc định đủ dùng)
        self.data_more = Expander(body, self.skin)
        self.data_more.label.configure(text='Advanced')
        row = ttk.Frame(self.data_more.body, style='CardInner.TFrame')
        row.pack(fill='x')
        ttk.Label(row, text='How many players', style='Card.TLabel').pack(side='left', padx=(0, px(6)))
        self.players_box = ttk.Combobox(row, values=list(PLAYERS), state='readonly', width=30, style='Card.TCombobox')
        self.players_box.set(next(k for k, v in PLAYERS.items() if v == self.cfg['players']))
        self.players_box.bind('<<ComboboxSelected>>', self.players_chosen)
        self.players_box.pack(side='left')
        self.show_data()

    # ------------------------------------------------------------ màu nền
    def apply_theme(self):
        c, s, px = self.palette(), self.style, self.skin.px
        s.theme_use('clam')
        self.skin.apply(c)
        s.configure('.', background=c['bg'], foreground=c['fg'], fieldbackground=c['panel'], bordercolor=c['border'],
                    lightcolor=c['bg'], darkcolor=c['bg'], troughcolor=c['hover'], insertcolor=c['fg'],
                    selectbackground=c['accent'], selectforeground=c['accent_fg'], focuscolor=c['bg'], font=(FONT, 9))
        s.map('.', foreground=[('disabled', c['disabled'])])
        for style in ('.', 'TButton', 'TEntry', 'TCombobox', 'TNotebook.Tab'):      # nền ảnh bo tròn = màu 4 góc, không đổi theo chuột
            s.map(style, background=[])
        s.configure('TLabel', background=c['bg'], foreground=c['fg'])
        s.configure('Muted.TLabel', foreground=c['muted'], font=(FONT, 8))
        s.configure('Card.TFrame', background=c['bg'])
        s.configure('CardInner.TFrame', background=c['card'])
        s.configure('Card.TLabel', background=c['card'], foreground=c['fg'])
        s.configure('CardMuted.TLabel', background=c['card'], foreground=c['muted'], font=(FONT, 8))
        s.configure('Big.TLabel', background=c['card'], foreground=c['fg'], font=(FONT + ' Semibold', 12))
        s.configure('Section.TLabel', background=c['card'], foreground=mix(c['fg'], c['muted'], 0.2), font=(FONT + ' Semibold', 10))
        for key in Skin.PILLS:
            s.configure(f'{key}.Pill.TLabel', background=c['bg'], foreground=c[key], padding=0, font=(FONT + ' Semibold', 9))
        s.configure('TButton', background=c['bg'], foreground=c['fg'], padding=(8, 2), width=0)
        s.map('TButton', foreground=[('disabled', c['disabled'])])
        s.configure('Card.TButton', background=c['card'])
        for kind, color in (('Accent', 'gold_fg'), ('Danger', 'accent_fg')):
            s.configure(f'{kind}.TButton', background=c['card'], foreground=c[color], padding=(16, 2), font=(FONT + ' Semibold', 9))
            s.map(f'{kind}.TButton', foreground=[('disabled', c['disabled'])])
        s.configure('Icon.TButton', padding=(5, 4))       # 4 nút ảnh biểu tượng góc trên
        s.layout('Info.TButton', [('Button.label', {'sticky': 'nswe'})])
        s.configure('Info.TButton', background=c['card'], padding=0)
        s.configure('TCheckbutton', background=c['card'], foreground=c['fg'], focuscolor=c['card'], padding=(0, 2))
        s.configure('TEntry', background=c['card'], foreground=c['fg'], insertcolor=c['fg'], padding=(4, 1))
        s.configure('TCombobox', foreground=c['fg'], padding=(6, 1))
        s.map('TCombobox', foreground=[('disabled', c['disabled']), ('readonly', c['fg'])], selectbackground=[('readonly', c['panel'])],
              selectforeground=[('readonly', c['fg'])])
        s.configure('Card.TCombobox', background=c['card'])
        s.configure('Run.Horizontal.TProgressbar', background=c['gold'], troughcolor=c['hover'], bordercolor=c['hover'],
                    lightcolor=c['gold'], darkcolor=c['gold'], thickness=6)
        s.configure('TNotebook', background=c['bg'], bordercolor=c['bg'], tabmargins=(0, 0, 0, 0))
        s.configure('TNotebook.Tab', background=c['bg'], foreground=c['muted'], padding=(12, 3, 12, 5))
        s.map('TNotebook.Tab', foreground=[('selected', c['fg']), ('active', c['fg'])])
        s.layout('Bare.TNotebook.Tab', [])
        s.configure('Bare.TNotebook', background=c['bg'], bordercolor=c['bg'], tabmargins=(0, 0, 0, 0))
        s.configure('TScrollbar', background=c['card'], troughcolor=c['card'], bordercolor=c['card'], lightcolor=c['card'],
                    darkcolor=c['card'])
        self.root.configure(bg=c['bg'])
        self.log_box.configure(bg=c['panel'], fg=c['fg'], selectbackground=c['accent'], selectforeground=c['accent_fg'])
        for box in (self.players_box, self.server_box):
            drop = f'{box.tk.call("ttk::combobox::PopdownWindow", box)}.f.l'
            box.tk.call(drop, 'configure', '-background', c['panel'], '-foreground', c['fg'],
                        '-selectbackground', c['accent'], '-selectforeground', c['accent_fg'])
        self.icons.show('theme', THEME_ICON[self.cfg['theme']])
        self.hero_grid.draw(c)
        self.show_record()
        if self.hero_win and self.hero_win.winfo_exists():
            self.hero_win.show(self.hero_win.hero)
        self.shown = None
        self.apply_topmost()
        self.apply_sound()
        self.apply_compact()
        self.show_owned()
        dark_title_bar(self.root, self.cfg['theme'] == 'dark')
        if self.hub:
            self.hub.report(theme=self.cfg['theme'])

    def set_theme(self, theme):
        if theme != self.cfg['theme']:
            self.toggle_theme()

    def toggle_theme(self):
        self.cfg['theme'] = 'dark' if self.cfg['theme'] == 'light' else 'light'
        self.apply_theme()
        self.render()

    def toggle_topmost(self):
        self.cfg['topmost'] = not self.cfg['topmost']
        self.apply_topmost()

    def apply_topmost(self):
        self.root.attributes('-topmost', self.cfg['topmost'])
        self.icons.show('pin', 'pin', on=self.cfg['topmost'])

    def toggle_sound(self):
        self.cfg['sound'] = not self.cfg['sound']
        self.apply_sound()
        if self.cfg['sound']:
            self.chime()

    def apply_sound(self):
        self.icons.show('sound', 'bell' if self.cfg['sound'] else 'bell_off', on=self.cfg['sound'])

    def chime(self):
        winsound.PlaySound(TURN_SOUND, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)

    def toggle_compact(self):
        self.cfg['compact'] = not self.cfg['compact']
        self.apply_compact()
        self.shown = None                       # ba cặp đổi chỗ: dưới bàn draft hay cuối bảng gợi ý
        self.render()

    def apply_compact(self):
        """Thu gọn: chỉ còn dòng trạng thái và gợi ý."""
        small, px = self.cfg['compact'], self.skin.px
        self.icons.show('size', 'expand' if small else 'shrink')
        if small:
            self.tabs.select(self.tab_draft)
            self.draft_left.pack_forget()
            self.advice_card.pack_configure(padx=0)
        else:
            self.draft_left.pack(side='left', fill='y', before=self.advice_card)
            self.advice_card.pack_configure(padx=(px(8), 0))
        self.tabs.configure(style='Bare.TNotebook' if small else 'TNotebook')
        self.root.update_idletasks()
        self.tabs.configure(height=self.tab_draft.winfo_reqheight(), width=self.tab_draft.winfo_reqwidth())
        # cỡ chung, cố định của mọi tool; thu gọn: cửa sổ chỉ vừa phần gợi ý
        self.root.minsize(*((1, 1) if small else (px(TOOL_SIZE[0]), px(TOOL_SIZE[1]))))
        if self.hub:
            self.hub.report(compact=small)

    # ------------------------------------------------------------ bàn draft
    @property
    def live(self):
        return self.watcher.draft if self.watcher else None

    def locked(self, action):
        """Chạy action() khi luồng đọc màn hình không ở giữa một lần đọc."""
        rec = self.watcher and self.watcher.rec
        if not rec:
            return action()
        with rec.lock:
            return action()

    def correct(self, key, value):
        """Sửa một ô rồi lưu lại nếu là trận đã ghi."""
        d = self.board_draft

        def change():
            d.correct(key, value)
            if d.folder:
                self.watcher.rec.write(d)
        self.locked(change)
        self.render()

    def clear_board(self):
        if self.live is None:
            self.board_draft = self.empty_board()
            self.render()

    def swap_first(self):
        self.correct('first_pick', 'opp' if self.board_draft.first_pick == 'me' else 'me')

    def taken(self, key):
        """Tướng không chọn được cho ô `key`: đã ở ô khác. Hai bên được pre-ban trùng tướng."""
        d = self.board_draft
        cells = {('pick', s, i): d.picks[s][i] for s in SIDES for i in range(5)}
        cells.update({('preban', s, i): d.prebans[s][i] for s in SIDES for i in range(2)
                      if key[0] == 'pick' or s == key[1]})
        return {hero for k, hero in cells.items() if hero and k != key}

    def hero_at(self, key):
        kind, side, i = key
        return (self.board_draft.picks if kind == 'pick' else self.board_draft.prebans)[side][i]

    def edit(self, key):
        """Bấm vào một thẻ hoặc pre-ban: mở cửa sổ chọn tướng."""
        kind, side, i = key
        d = self.board_draft
        now = self.hero_at(key)
        owner = 'Your' if side == 'me' else "Opponent's"
        no = d.pick_no(side, i) if kind == 'pick' else None
        title = f"{owner} {f'pick #{no}' if no else 'card ' + str(i + 1) if kind == 'pick' else f'pre-ban {i + 1}'}"
        taken = self.taken(key)

        def choose(value):
            if self.board_draft is not d:           # trận mới đã bắt đầu trong lúc chọn
                return
            if value == 'ban':
                self.correct(('banned', side), i)
            else:
                self.correct(key, value)
        if self.picker and self.picker.winfo_exists():
            self.picker.destroy()
        self.picker = Picker(self, title, [(c, n) for c, n in self.heroes() if c not in taken], choose, can_clear=bool(now),
                             can_ban=kind == 'pick' and i != GUARD and bool(now) and d.banned[side] != i)

    def take(self, heroes, hero):
        """Bấm vào một dòng gợi ý. Đang tự điền bàn: đặt các tướng của dòng vào lượt kế tiếp; còn lại: xem chi tiết."""
        turn = advisor.next_turn(self.board_draft)
        if self.live is None and turn and self.kind in ('pick', 'opp_pick'):
            for n, h in enumerate(heroes):
                self.correct(('pick', turn[0], turn[1] + n), h)
        else:
            self.show_hero(hero)

    def show_hero(self, hero):
        if not hero:
            return
        if not (self.hero_win and self.hero_win.winfo_exists()):
            self.hero_win = HeroWindow(self)
        self.hero_win.show(hero)

    # ------------------------------------------------------------ vẽ
    def poll(self):
        try:
            while True:
                kind, data = self.msgs.get_nowait()
                if kind == 'status':
                    self.status = data
                else:
                    {'update': self.show_progress, 'updated': self.update_finished, 'record': self.record_loaded}[kind](*data)
        except queue.Empty:
            pass
        self.render()
        self.alert()
        self.poll_job = self.root.after(150, self.poll)

    def alert(self):
        """Âm báo khi tới lượt mình pick hoặc tới lúc ban."""
        stage = self.live.stage if self.live is not None else None
        if stage != self.heard and stage in ('my_turn', 'ban') and self.cfg['sound']:
            self.chime()
        self.heard = stage

    def render(self):
        """Vẽ lại bàn và gợi ý nếu có gì đổi."""
        live = self.live
        if live is not None:
            self.board_draft = live
        d = self.board_draft

        def look():
            if live is None:
                d.stage = None                      # trận đã xong hoặc bàn tự điền: không còn chữ báo lượt
            turn = advisor.next_turn(d)
            v = advisor.view(self.adviser, d) if self.adviser else {
                'kind': 'wait', 'title': 'No match data yet', 'rows': [], 'note': 'Open the Data tab and press Update data.'}
            state = (d.stage, d.first_pick, d.prebans, {s: list(d.picks[s]) for s in SIDES}, {s: list(d.held[s]) for s in SIDES},
                     dict(d.banned), turn, v, self.status, live is None)
            return state, turn, v
        state, turn, v = self.locked(look)
        if state == self.shown:
            return
        self.shown = state
        c = self.palette()
        color, text = STAGES[d.stage] if live is not None and d.stage else STATUS[self.status[0]]
        self.pill.configure(text='● ' + text, style=f'{color}.Pill.TLabel')
        if self.hub:
            self.hub.report(status=[color, text])
        detail = 'Click a card to correct it' if live is not None else self.status[1]
        self.detail.configure(text='' if live is None and self.status[0] in ('no_game', 'hidden') else detail)     # nhãn đã nói đủ
        self.first_btn.configure(text={'me': 'You pick first', 'opp': 'Opponent picks first', None: 'Who picks first?'}[d.first_pick])
        self.clear_btn.state(['disabled' if live is not None else '!disabled'])
        self.locked(lambda: self.board.render(d, c, turn and turn[:2]))
        self.advice_title.configure(text=v['title'])
        self.kind = v['kind']
        self.advice.render(v, c, pairs=self.cfg['compact'])
        self.pairs.render(v, c)

    def warm_icons(self, todo=None):
        """Dựng dần ảnh tướng của cửa sổ chọn tướng và tab My heroes, mỗi lần khoảng 8 ms, để lần bấm đầu tiên cũng mở ngay."""
        if todo is None:
            size = self.skin.px(HeroGrid.ICON)
            todo = iter([(code, size, dim) for dim in (False, True) for code, _ in self.heroes()
                         if os.path.exists(os.path.join(art.ART, 'round', code + '.png'))])
        self.warm_job, end = None, time.perf_counter() + 0.008
        for args in todo:
            self.pictures.icon(*args)
            if time.perf_counter() > end:
                self.warm_job = self.root.after(15, self.warm_icons, todo)
                break

    # ------------------------------------------------------------ tướng của mình
    def show_owned(self):
        n, total = len(self.owned), len(self.hero_grid.heroes)
        self.owned_label.configure(text=f'{n} of {total} heroes' if n else 'Click the heroes you own')

    def owned_changed(self):
        self.show_owned()
        if self.adviser:
            self.adviser.set_owned(self.owned)
        if self.save_job:
            self.root.after_cancel(self.save_job)
        self.save_job = self.root.after(400, self.save_owned)

    def save_owned(self):
        self.save_job = None
        advisor.write_owned(self.owned, self.names, self.owned_path)

    def toggle_owned(self, code):
        self.owned ^= {code}
        self.hero_grid.refresh(code)
        self.owned_changed()

    def own_all(self, on):
        """Áp dụng cho những tướng đang hiện (sau khi tìm)."""
        for code in self.hero_grid.shown:
            if (code in self.owned) != on:
                self.owned ^= {code}
                self.hero_grid.refresh(code)
        self.owned_changed()

    # ------------------------------------------------------------ thành tích của mình
    def tab_changed(self, _=None):
        if self.tabs.select() == str(self.tab_record) and self.cfg['account'] and not self.record_fresh:
            self.load_record()

    def load_record(self):
        text = self.account_box.get()
        if self.record_busy or not text.strip():
            return
        saved = self.cfg['account']
        account, world = record.parse_account(text)
        world = world or record.SERVERS[self.server_box.get()]
        if saved and (account, world) == (saved['name'], saved['world']):
            account = saved['no']                   # đã biết mã số, khỏi tải lại danh sách người chơi
        self.record_busy = True
        self.record_btn.state(['disabled'])
        self.record_label.configure(text='Loading from the official match history...')
        threading.Thread(target=self.fetch_record, args=(account, world), daemon=True).start()

    def fetch_record(self, account, world):
        """Chạy ở luồng riêng."""
        try:
            got, error = record.load(account, world, self.record_db), None
        except record.AccountError as e:
            got, error = None, str(e)
        except Exception:
            log_error(traceback.format_exc())
            got, error = None, 'The official match history did not answer. Try again later. Details: logs/app_error.log'
        self.post('record', (got, error))

    def record_loaded(self, got, error):
        self.record_busy = False
        self.record_btn.state(['!disabled'])
        if error:
            self.record_label.configure(text=error)
            return
        self.record_fresh, self.season = True, got['season']
        self.cfg['account'] = {k: got[k] for k in ('no', 'world', 'name')}
        self.account_box.delete(0, 'end')
        self.account_box.insert(0, got['name'])
        self.server_box.set(next(k for k, v in record.SERVERS.items() if v == got['world']))
        self.show_record()

    def show_record(self):
        account, c = self.cfg['account'], self.palette()
        s = record.summary(account['no'], account['world'], self.record_db) if account else None
        rate = lambda n, won: f'{won / n:.0%}   {won} of {n}' if n else 'No matches'
        for key, label in self.record_stats.items():
            label.configure(text='-' if not s else rate(s['games'], s['won']) if key == 'all' else rate(*s[key]))
        if s:
            text = f"{s['games']} matches saved, {day_text(s['days'][0])} to {day_text(s['days'][1])}."
            if self.season:
                text += ' Official total for {name}: {won} won, {lost} lost.'.format(**self.season)
            self.record_label.configure(text=text)
        elif account:
            self.record_label.configure(text='No World Arena matches found for this account yet.')

        def win(h):
            if not h['fought']:
                return '-', 'muted'
            return f"{h['won'] / h['fought']:.0%}", ('fg', 'ok', 'bad')[record.verdict(h['won'], h['fought'], s['won'] / s['games'])]
        mine = [(h['hero'], [(str(h['picked']), 'fg'), (f"{1 - h['fought'] / h['picked']:.0%}", 'muted'), win(h)])
                for h in (s['heroes'] if s else ())]
        hard = [(h['hero'], [(str(h['fought']), 'fg'), win(h)]) for h in (s['opponents'] if s else ())]
        self.my_table.render('Your heroes', mine, c)
        self.opp_table.render('Hardest opponents', hard, c, f'Heroes you fought at least {record.MIN_MET} times appear here.')

    # ------------------------------------------------------------ dữ liệu trận
    def show_data(self):
        if self.adviser:
            m = self.adviser.m
            learned = datetime.datetime.fromtimestamp(os.path.getmtime(advisor.MODEL))
            self.data_label.configure(text=f"{int(m['matches']):,} matches, {day_text(m['days'][0])} to {day_text(m['days'][1])}. "
                                           f"Last update: {learned:%d %b %Y, %H:%M}.")
        else:
            self.data_label.configure(text='No match data yet. Press Update data.')

    def players_chosen(self, _=None):
        self.cfg['players'] = PLAYERS[self.players_box.get()]
        self.players_box.selection_clear()

    def toggle_auto(self):
        self.cfg['auto_update'] = self.auto_var.get()
        if self.updater and self.updater.auto and not self.cfg['auto_update']:
            self.toggle_update()

    def auto_check(self):
        self.auto_job = self.root.after(AUTO_NEXT, self.auto_check)
        if (self.cfg['auto_update'] and not self.auto_off and not self.updater and self.live is None
                and update_due(load_update(self.update_state), datetime.datetime.now())):
            self.start_update(auto=True)

    def toggle_update(self):
        if self.updater:
            self.auto_off = True
            self.updater.stop()
            self.update_btn.state(['disabled'])
        else:
            self.start_update()

    def start_update(self, auto=False):
        state = load_update(self.update_state)
        state['since'] = update_since(state, datetime.datetime.now())
        save_update(state, self.update_state)
        self.tabs.tab(self.tab_data, text='Data (updating)')
        self.log_box.configure(state='normal')
        self.log_box.delete('1.0', 'end')
        self.log_box.configure(state='disabled')
        self.update_btn.configure(text='Stop', style='Danger.TButton')
        self.players_box.state(['disabled'])
        self.update_view.pack(fill='both', expand=True, after=self.update_label)
        self.updater = Updater(self.post, self.cfg['players'], state['since'], auto)
        self.updater.start()

    def show_progress(self, percent, text):
        if percent is not None:
            self.bar.configure(value=percent)
        self.update_label.configure(text=text)
        self.log_box.configure(state='normal')
        self.log_box.insert('end', text + '\n')
        self.log_box.see('end')
        self.log_box.configure(state='disabled')

    def update_finished(self, ok, text):
        self.updater = None
        self.tabs.tab(self.tab_data, text='Data')
        self.show_progress(100 if ok else 0, text)
        self.update_view.pack_forget()          # dòng kết quả vẫn hiện ở update_label
        self.update_btn.configure(text='Update data', style='Accent.TButton')
        self.update_btn.state(['!disabled'])
        self.players_box.state(['!disabled', 'readonly'])
        if ok:
            save_update({'since': None, 'finished': datetime.datetime.now()}, self.update_state)
            self.use_new_data()

    def use_new_data(self):
        """Đổi sang mô hình mới, tướng mới và ảnh mẫu mới, nhưng không cắt ngang một trận đang draft."""
        if self.live is not None:
            self.root.after(5000, self.use_new_data)
            return
        self.names.update(art.hero_names())
        self.items = art.item_names()
        self.adviser = self.advice.adviser = self.pairs.adviser = self.load_adviser()
        self.hero_grid.set_heroes(self.heroes())
        self.show_owned()
        self.show_data()
        if self.watcher:
            self.watcher.stopping.set()
        self.start_watcher()

    def open_drafts(self):
        os.makedirs(watch.OUT, exist_ok=True)
        os.startfile(watch.OUT)

    # ------------------------------------------------------------ đóng
    def close(self):
        """Trả về False nếu người dùng chọn không đóng."""
        if self.updater:
            if not self.updater.auto and not (self.hub and self.hub.gone) and not messagebox.askyesno(
                    APP_TITLE, 'The data update is still running. Close anyway? The next update continues from here.', parent=self.root):
                return False
            self.updater.stop()
        if self.save_job:
            self.root.after_cancel(self.save_job)
            self.save_owned()
        if self.watcher:
            self.watcher.stopping.set()
            self.watcher.join(3)                    # để trận đang theo dõi được ghi xuống đĩa
        self.root.after_cancel(self.poll_job)
        for job in (self.auto_job, self.warm_job):
            if job:
                self.root.after_cancel(job)
        self.cfg['pos'] = [self.root.winfo_x(), self.root.winfo_y()]
        save_settings(self.cfg, self.settings_path)
        self.root.destroy()


def report_error(exc, val, tb):
    """Lỗi trong giao diện: pythonw không có console, nên ghi ra file và báo bằng hộp thoại."""
    log_error(''.join(traceback.format_exception(exc, val, tb)))
    messagebox.showerror(APP_TITLE, f'{val!r}\nDetails: logs/app_error.log')


def single_instance(name='Local\\E7DraftHelper'):
    """Chỉ chạy một cửa sổ; đã có thì đưa cửa sổ đó lên trước và trả về None. Giữ giá trị trả về tới khi thoát."""
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    mutex = kernel32.CreateMutexW(None, False, name)
    if ctypes.get_last_error() != 183:              # ERROR_ALREADY_EXISTS
        return mutex
    hwnd = ctypes.windll.user32.FindWindowW('TkTopLevel', APP_TITLE)
    if hwnd:
        ctypes.windll.user32.ShowWindow(hwnd, 9)
        ctypes.windll.user32.SetForegroundWindow(hwnd)
    return None


def first_start():
    """Bản .exe: chép dữ liệu đi kèm (mới hơn bản đang có) ra thư mục dữ liệu, và tải ảnh tướng ở lần mở đầu tiên."""
    for name in ('assets/heroes.json', 'assets/items.json', 'data/model.npz', 'data/gear.json'):
        src, dst = os.path.join(HERE, name), os.path.join(art.DATA, *name.split('/'))
        if not os.path.exists(dst) or os.path.getmtime(src) > os.path.getmtime(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            if dst == advisor.MODEL:                # dữ liệu đi kèm còn mới thì chưa cần tự cập nhật
                save_update({'since': None, 'finished': datetime.datetime.fromtimestamp(os.path.getmtime(src))})
    done = os.path.join(art.ART, 'complete')
    if not os.path.exists(done):
        def show(part):
            EmbeddedRoot._send({'status': ['warn', f'First start: {part:.0%}']})
        EmbeddedRoot._send({'loading': True})           # mọi file tải dở đều được tải lại khi chưa có file `complete`
        show(0)
        art.update(progress=lambda part: show(part * 0.3))
        art.update_items(progress=lambda part: show(0.3 + part * 0.7))
        open(done, 'w').close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--video')
    ap.add_argument('--speed', type=float, default=1.0)
    ap.add_argument('--embed', nargs=2, metavar=('FRAME', 'THEME'), help='used by Arkysuite')
    a = ap.parse_args()
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (OSError, AttributeError):
        pass
    mutex = single_instance()
    if not mutex:
        return
    if art.DATA != HERE:
        first_start()
    root = EmbeddedRoot(*a.embed) if a.embed else tk.Tk()
    root.report_callback_exception = report_error
    App(root, a.video, a.speed, os.path.join(LOGS, 'video_drafts') if a.video else watch.OUT)
    root.mainloop()


if __name__ == '__main__':
    main()
