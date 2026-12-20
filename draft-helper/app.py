"""Giao diện Draft Helper: cùng kiểu với các tool Epic Seven khác (ui_style.py). Chữ trên giao diện: tiếng Anh hoặc tiếng Việt
(i18n.py).

    pythonw app.py                          # theo dõi cửa sổ game
    python app.py --video tran.mp4 --speed 4    # chạy thử trên video quay toàn màn hình game

Tab Draft: bàn draft + gợi ý. Có trận thì bàn chạy theo game; không có trận thì tự điền để thử. Bấm vào thẻ để sửa.
Tab My heroes: tướng mình có (owned.txt). Tab Speed: ai đi trước theo tốc độ gõ vào, và hai tướng so tốc độ trong trận thật
(speed.py). Tab My record: thành tích của mình từ lịch sử đấu chính thức. Tab Data: tải trận
mới và học lại, chạy ở tiến trình riêng; tự chạy khi lần trước đã quá AUTO_DAYS ngày. Bấm chuột phải vào một tướng ở bất cứ đâu để xem chi tiết.
"""
import argparse
import collections
import ctypes
import datetime
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import traceback
from tkinter import messagebox, ttk

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared'))     # phần dùng chung của các tool
import advisor
import art
import i18n
import record
import report
import stove
import usage_stats
import watch
from hub_link import TOOL_SIZE, VERSION, EmbeddedRoot, single_instance
from i18n import t
from numfmt import NO_DATA, number, percent
from speed import MIN_PAIR, RANDOM_CR, SPEED, first_chance, head_to_head, load_table, sure_first
from tracker import GUARD, SIDES, Draft
from ui_style import (CARD_PAD, TITLE_GAP, FONT_BODY, FONT_STRONG, MARGIN, PALETTES, THEME_ICON, Expander, IconBar, Skin, Tip, apply_base_styles,
                      color_dropdown, dark_title_bar, info_button, on_screen, play_file, play_sound, slide_switch,
                      theme_transition, title_note)
from watch import status_text
from widgets import BOARD_W, FONT, Board, HeroDetails, HeroGrid, HeroTable, Pairs, Pictures, Suggestions

APP_TITLE = 'Draft Helper'
HERE = os.path.dirname(os.path.abspath(__file__))
LOGS = os.path.join(art.DATA, 'logs')
SETTINGS = os.path.join(art.DATA, 'settings.json')
TURN_SOUND = os.path.join(HERE, 'assets', 'turn.wav')            # tới lượt mình pick
BAN_SOUND = os.path.join(HERE, 'assets', 'ban.wav')              # tới lúc ban
DEFAULTS = {'theme': 'dark', 'topmost': True, 'compact': False, 'sound': True, 'auto_update': True, 'players': 1000, 'pos': None, 'account': None,
            'language': None,           # language None: theo ngôn ngữ của Windows
            'my_grade': None, 'opp_grade': None, 'rule': None}      # hạng hai bên (advisor.GRADES), luật Warfare; None = không rõ / không có
# luật Warfare đã gặp trong lịch sử đấu (mã của game -> khoá chữ); luật lạ thì ghi theo mã (rule_text)
WARFARE_GRADES = advisor.GRADES[:advisor.GRADES.index('champion') + 1]      # luật Warfare chỉ có ở trận Champion trở lên
RULE_TEXT = {'rta_cs_heal_shield_up_desc': 'rule_heal_shield', 'rta_cs_dodge_down_desc': 'rule_dodge_down',
             'rta_cs_resist_up_50_desc': 'rule_resist_50', 'rta_cs_soulburn_dmg_up_desc': 'rule_soulburn'}
UPDATE_STATE = os.path.join(art.DATA, 'data', 'update.json')
AUTO_DAYS, ART_DAYS, RESUME_DAYS = 3, 1, 7       # tự cập nhật dữ liệu / kiểm ảnh tướng mới / bỏ lần dở dang quá cũ
AUTO_FIRST, AUTO_NEXT = 60_000, 1_800_000           # mili giây: lần xét đầu sau khi mở tool, và giữa các lần sau
# Màu của nhãn trạng thái; chữ là stage_<mã> / status_<mã> trong i18n
STAGES = {'my_turn': 'accent', 'opp_turn': 'muted', 'ban': 'warn', 'ready': 'ok'}
STATUS = {'loading': 'muted', 'no_game': 'muted', 'hidden': 'warn', 'bad_size': 'warn', 'ok': 'ok', 'video': 'accent', 'ended': 'muted',
          'error': 'bad'}
PLAYERS = {300: 15, 1000: 40, 2000: 80}             # số người chơi lấy trận: số phút cần khoảng chừng
TABS = ('draft', 'heroes', 'speed', 'record', 'data')
# Báo lỗi (report.py): cài đặt đi kèm file báo lỗi (không bao giờ có tài khoản), số lượt draft mới nhất lấy ảnh khi người chơi tích
REPORT_SETTINGS = ('theme', 'topmost', 'compact', 'sound', 'auto_update', 'players', 'language')
REPORT_DRAFTS = 5


# ---------------------------------------------------------------- cài đặt
def load_settings(path=SETTINGS):
    """Giá trị sai kiểu hoặc lạ thì dùng mặc định. Xét kiểu trước khi tra trong bảng: list hay dict làm `in` báo lỗi
    (unhashable), còn 1000.0 == 1000 nên số thực lọt qua phép `in` rồi hỏng ở chỗ khác (--players 1000.0)."""
    try:
        with open(path, encoding='utf-8') as f:
            got = json.load(f)
    except (OSError, ValueError):
        got = {}
    got = got if isinstance(got, dict) else {}
    pos, account = got.get('pos'), got.get('account')
    word = lambda x, table: type(x) is str and x in table
    good = {'theme': word(got.get('theme'), PALETTES), 'topmost': type(got.get('topmost')) is bool,
            'compact': type(got.get('compact')) is bool, 'sound': type(got.get('sound')) is bool,
            'auto_update': type(got.get('auto_update')) is bool,
            'players': type(got.get('players')) is int and got.get('players') in PLAYERS,
            'pos': isinstance(pos, list) and len(pos) == 2 and all(type(x) is int for x in pos),
            # mã số tài khoản: số nguyên dương SQLite giữ được (lớn hơn thì record.summary báo OverflowError)
            'account': isinstance(account, dict) and type(account.get('no')) is int and 0 < account['no'] < 2 ** 63
            and type(account.get('name')) is str and word(account.get('world'), record.SERVERS.values()),
            'language': word(got.get('language'), i18n.LANGUAGES),
            'my_grade': word(got.get('my_grade'), advisor.GRADES), 'opp_grade': word(got.get('opp_grade'), advisor.GRADES),
            'rule': type(got.get('rule')) is str and 0 < len(got['rule']) <= 80}
    return {k: got[k] if good[k] else v for k, v in DEFAULTS.items()}


def save_settings(cfg, path=SETTINGS):
    report.write_json(path, cfg)


def load_update(path=UPDATE_STATE):
    """Tiến độ cập nhật dữ liệu: finished = lần xong gần nhất; since = mốc --since của lần đang dở, None nếu không dở;
    art = lần kiểm ảnh tướng mới gần nhất."""
    try:
        with open(path, encoding='utf-8') as f:
            got = json.load(f)
        return {k: datetime.datetime.fromisoformat(got[k]) if got.get(k) else None for k in ('since', 'finished', 'art')}
    except (OSError, ValueError, KeyError, TypeError):
        return {'since': None, 'finished': None, 'art': None}


def save_update(state, path=UPDATE_STATE):
    report.write_json(path, {k: v and v.isoformat(timespec='seconds') for k, v in state.items()}, indent=None)


def update_due(state, now):
    return state['finished'] is None or now - state['finished'] > datetime.timedelta(days=AUTO_DAYS)


def art_due(state, now):
    last = max((t for t in (state.get('art'), state.get('finished')) if t is not None), default=None)
    return last is None or now - last > datetime.timedelta(days=ART_DAYS)


def update_since(state, now):
    """Làm tiếp lần đang dở, trừ khi nó đã quá cũ."""
    since = state['since']
    if since and now - since < datetime.timedelta(days=RESUME_DAYS):
        return since
    return now - datetime.timedelta(hours=stove.REFRESH_HOURS)


def day_text(iso):
    return datetime.date.fromisoformat(str(iso)).strftime(t('date')).lstrip('0')


_last_error = ''        # lỗi gần nhất của lần chạy này, bản gọn (report.short_error): dòng "Last error" của báo lỗi


def log_error(text, error=None):
    """Ghi lỗi vào logs/app_error.log và nhớ bản gọn của nó cho báo lỗi. error: ngoại lệ; mặc định là lỗi đang được xử lý
    (gọi trong khối except)."""
    global _last_error
    _last_error = report.short_error(error if error is not None else sys.exc_info()[1]) or text.strip()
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
            self.post('status', ('error', str(e)))

    @property
    def draft(self):
        return self.rec.tracker.draft if self.rec else None


class Updater(threading.Thread):
    """Tải ảnh tướng, thu thập trận, học lại: ba tiến trình lần lượt, ưu tiên thấp để không làm giật game."""

    def __init__(self, post, players, since, auto=False):
        super().__init__(daemon=True)
        self.post, self.players, self.auto = post, players, auto
        self.proc, self.stopped = None, False
        self.steps = [(t('step_art'), ['art.py'], 0, 3),
                      (t('step_matches'), ['stove.py', '--players', str(players), '--since', since.isoformat(timespec='seconds')], 3, 92),
                      (t('step_learn'), ['train.py'], 92, 100)]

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
                    raise RuntimeError(t('step_failed', step=text))
            self.post('updated', (not self.stopped, t('update_stopped') if self.stopped else t('update_done')))
        except Exception as e:
            self.post('updated', (False, str(e)))

    def stop(self):
        self.stopped = True
        if self.proc and self.proc.poll() is None:
            self.proc.kill()


def rule_text(code):
    """Tên luật Warfare để hiện: luật đã biết lấy chữ trong i18n, luật lạ ghi theo mã của game."""
    if code in RULE_TEXT:
        return t(RULE_TEXT[code])
    return code.removeprefix('rta_cs_').removesuffix('_desc').replace('_', ' ').capitalize()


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
        self.grid_ = HeroGrid(box, app.pictures, px, heroes, self._done, app.show_hero, columns=6, rows=4, info=app.info)
        self.grid_.pack(fill='both', expand=True)
        if can_clear:
            ttk.Button(self.grid_.bar, text=t('btn_clear'), style='Card.TButton', command=lambda: self._done(None)).pack(side='right')
        if can_ban:
            ttk.Button(self.grid_.bar, text=t('btn_mark_banned'), style='Card.TButton',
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
                 update_state=UPDATE_STATE, start=True, speed_file=SPEED):
        self.root, self.settings_path, self.owned_path = root, settings, owned
        self.video = video
        self.record_db, self.update_state, self.speed_file = record_db, update_state, speed_file
        self.cfg = load_settings(settings)
        self.hub = root if isinstance(root, EmbeddedRoot) else None       # đang nằm trong cửa sổ chung Arkysuite
        if self.hub:
            self.cfg['theme'], self.hub.on_theme = self.hub.theme, self.set_theme
            self.cfg['language'], self.hub.on_language = self.hub.language or self.cfg['language'], self.set_language
            if self.hub.sound is not None:
                self.cfg['sound'] = self.hub.sound
            if self.hub.topmost is not None:
                self.cfg['topmost'] = self.hub.topmost
            self.hub.on_sound = lambda v: self.set_sound(v, from_hub=True)
            self.hub.on_topmost = self.set_topmost
            self.hub.report(sound=bool(self.cfg['sound']))
        i18n.set_language(self.cfg['language'] or i18n.detect())
        self._texts = []                            # (widget, khoá chữ, tham số): đổi chữ khi đổi ngôn ngữ
        self.msgs = queue.Queue()
        self.make_watcher = lambda: Watcher(out, self.post, video, speed)
        self.watcher, self.updater, self.picker, self.hero_win = None, None, None, None
        self.kind, self.heard = None, None          # loại gợi ý đang hiện; lượt đã báo bằng âm thanh
        self.record_fresh, self.record_busy, self.season = False, False, None
        self.record_late = False                    # tab My record đang ẩn: bảng thành tích vẽ khi mở tab
        # tab Speed, ô Trong trận thật: hai tướng a, b; got = kết quả speed.head_to_head; error = khoá chữ báo lỗi;
        # matches = số trận có thanh lượt mà speed.json đếm từ đó; days = [ngày đầu, ngày cuối] của các trận đó ([] với file cũ)
        self.h2h = {'a': None, 'b': None, 'busy': False, 'got': None, 'error': None, 'matches': None, 'days': None}
        self.warm_job, self.auto_job, self.auto_off, self.art_busy = None, None, False, False     # auto_off: người dùng đã bấm Stop trong lần mở này
        self.art_checked_draft = None               # trận live đã kích hoạt kiểm ảnh tướng mới vì thiếu pre-ban
        self.status, self.shown, self.save_job = ('loading', None), None, None     # status: (mã, cỡ cửa sổ game / tên video / lỗi)
        self.board_draft = self.empty_board()
        # Báo lỗi / Góp ý (report.py): menu của nút con bọ ở góc trên và lời mời báo lỗi sau một lỗi bất ngờ (report_error).
        # File báo lỗi nằm ở thư mục dữ liệu (nơi có settings.json); notes: nhật ký của lần chạy này (tình trạng cửa sổ game, cập nhật dữ liệu)
        self.drafts, self.notes = out, collections.deque(maxlen=report.LOG_LINES)
        self.report_ctx = {'tool': APP_TITLE, 'key': 'draft-helper', 'version': VERSION,
                           'data': os.path.dirname(os.path.abspath(settings)), 'details': self.report_details,
                           'last_error': lambda: _last_error, 'log_tail': lambda: '\n'.join(self.notes),
                           'make_file': self.report_files, 'pictures': 'drafts', 'busy': lambda: self.live is not None,
                           'latest': report.latest_known, 'names': self.report_names}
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
        self.info = art.hero_info() if os.path.exists(art.HEROES) else {}       # hệ và class, cho nút lọc của ô tìm tướng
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
            messagebox.showwarning(APP_TITLE, t('owned_unreadable', error=e, file=os.path.basename(kept)))
            return set()

    def load_adviser(self):
        if not os.path.exists(advisor.MODEL):
            return None
        adviser = advisor.Advisor(owned=self.owned)
        adviser.set_context(self.cfg['my_grade'], self.cfg['opp_grade'], self.rule_now())
        return adviser

    def start_watcher(self):
        self.status = ('loading', None)
        self.watcher = self.make_watcher()
        self.watcher.start()

    # ------------------------------------------------------------ dựng giao diện
    def build(self):
        px = self.skin.px
        main = ttk.Frame(self.root, padding=self.skin.pad(MARGIN))
        main.pack(fill='both', expand=True)
        head = ttk.Frame(main)
        head.pack(fill='x', pady=(0, px(4)))
        self.pill = ttk.Label(head, style='muted.Pill.TLabel')
        self.pill.pack(side='left')
        self.detail = ttk.Label(head, style='Muted.TLabel', wraplength=px(330))
        self.detail.pack(side='left', padx=px(8))
        # 4 nút cố định góc trên bên phải, giống mọi tool của Arkysuite: âm báo, ghim, thu gọn / hiện đủ, màu nền; rồi nhóm nút
        # liên kết: GitHub, Báo lỗi / Góp ý (một nút, mở menu), Ủng hộ (ẩn khi thu gọn: show_size)
        self.icons = IconBar(head, self.skin, {'sound': self.toggle_sound, 'pin': self.toggle_topmost,
                                               'size': self.toggle_compact, 'theme': self.toggle_theme},
                             {key: self.bar_tip(key) for key in IconBar.ORDER}, lang=i18n.get_language, report=self.open_report)
        self.icons.frame.pack(side='right')
        self.tabs = ttk.Notebook(main, takefocus=False)
        self.tabs.pack(fill='both', expand=True)
        tabs = [ttk.Frame(self.tabs, padding=(0, px(8), 0, 0)) for _ in TABS]
        self.tab_draft, self.tab_heroes, self.tab_speed, self.tab_record, self.tab_data = self.tab_frames = tabs
        for tab, key in zip(tabs, TABS):
            self.tabs.add(tab, text=t('tab_' + key))
        self.build_draft(px)
        self.build_heroes(px)
        self.build_speed(px)
        self.build_record(px)
        self.build_data(px)
        self.tabs.bind('<<NotebookTabChanged>>', self.tab_changed)

    def _tr(self, widget, key, **kw):
        """Đặt chữ cho widget theo ngôn ngữ đang dùng và ghi nhớ để đổi khi đổi ngôn ngữ."""
        self._texts.append((widget, key, kw))
        widget.configure(text=t(key, **kw))
        return widget

    def card(self, parent, key, **pack):
        """Khung bo góc có dòng tiêu đề (khoá chữ, '' = tool tự đặt). Trả về (khung, dòng tiêu đề, nhãn tiêu đề, phần thân)."""
        px = self.skin.px
        frame = ttk.Frame(parent, style='Card.TFrame', padding=self.skin.pad(CARD_PAD))
        frame.pack(fill='both', **pack)
        head = ttk.Frame(frame, style='CardInner.TFrame')
        head.pack(fill='x', pady=(0, px(TITLE_GAP)))
        label = ttk.Label(head, style='Section.TLabel')
        label.pack(side='left')
        if key:
            self._tr(label, key)
        body = ttk.Frame(frame, style='CardInner.TFrame')
        body.pack(fill='both', expand=True)
        return frame, head, label, body

    def build_draft(self, px):
        # Hai cột: bên trái bàn draft và dưới nó ba cặp tướng của lượt chọn hai tướng, bên phải gợi ý
        self.draft_left = ttk.Frame(self.tab_draft)
        self.draft_left.pack(side='left', fill='y')
        _, head, _, body = self.card(self.draft_left, 'card_draft')
        self.clear_btn = self._tr(ttk.Button(head, style='Card.TButton', command=self.clear_board), 'btn_clear')
        self.clear_btn.pack(side='right')
        self.first_btn = ttk.Button(head, style='Card.TButton', command=self.swap_first)
        self.first_btn.pack(side='right', padx=px(6))
        self.first_tip = Tip(self.first_btn, t('tip_first'))
        row = ttk.Frame(body, style='CardInner.TFrame')        # hạng hai bên và luật Warfare: đổi gợi ý pick
        row.pack(fill='x', pady=(0, px(10)))
        self.context_boxes = {}
        # hai ô hạng trên một dòng, luật Warfare một dòng riêng: tên luật dài ("Tăng sát thương Soul Burn")
        for key, label, width, r, c in (('my_grade', 'my_rank', 14, 0, 0), ('opp_grade', 'opp_rank', 14, 0, 2),
                                         ('rule', 'warfare', 26, 1, 0)):
            self._tr(ttk.Label(row, style='Card.TLabel'), label).grid(row=r, column=c, sticky='w', padx=(px(10) if c else 0, px(4)),
                                                                      pady=(px(4) if r else 0, 0))
            box = ttk.Combobox(row, state='readonly', width=width, style='Card.TCombobox')
            box.bind('<<ComboboxSelected>>', lambda e, key=key: self.context_chosen(key))
            box.grid(row=r, column=c + 1, columnspan=3 if r else 1, sticky='ew', pady=(px(4) if r else 0, 0))
            self.context_boxes[key] = box
        for c in (1, 3):                                    # các ô giãn tới mép phải bàn draft
            row.columnconfigure(c, weight=1, uniform='context')
        self.context_tip = Tip(row, t('tip_context'))
        self.board = Board(body, self.pictures, px, self.names, self.edit, lambda key: self.show_hero(self.hero_at(key)))
        self.board.pack()
        self.show_context()
        body = self.card(self.draft_left, 'card_pairs', expand=True, pady=(px(8), 0))[3]
        self.pairs = Pairs(body, self.pictures, px, self.adviser, self.take, self.show_hero)
        self.pairs.pack(fill='both', expand=True)
        self.advice_card, head, self.advice_title, body = self.card(self.tab_draft, '', side='left', expand=True,
                                                                    padx=(px(8), 0))
        self.help_btn = info_button(head, self.skin, lambda: messagebox.showinfo(t('help_title'), t('help'), parent=self.root),
                                    i18n.get_language)
        self.help_btn.pack(side='left', padx=(px(4), 0))
        self._tr(title_note(head), 'right_click_hint')
        self.advice = Suggestions(body, self.pictures, px, self.adviser, self.take, self.show_hero)
        self.advice.pack()

    def build_heroes(self, px):
        _, head, self.owned_label, body = self.card(self.tab_heroes, '', expand=True)
        for key, on in (('untick_all', False), ('tick_all', True)):
            self._tr(ttk.Button(head, style='Card.TButton', command=lambda on=on: self.own_all(on)), key).pack(side='right', padx=(px(6), 0))
        self.hero_grid = HeroGrid(body, self.pictures, px, self.heroes(), self.toggle_owned, self.show_hero,
                                  lambda code: code in self.owned, rows=5, columns=13, lazy=True, info=self.info)
        self.hero_grid.pack(fill='both', expand=True)

    def build_speed(self, px):
        # Hai thẻ cạnh nhau, rộng bằng nhau, cao vừa nội dung: bên trái tính ai đi trước từ tốc độ gõ vào, bên phải so hai tướng
        # trong trận thật
        holders = [ttk.Frame(self.tab_speed) for _ in range(2)]
        for n, holder in enumerate(holders):
            self.tab_speed.columnconfigure(n, weight=1, uniform='speed')
            holder.grid(row=0, column=n, sticky='nsew', padx=(0, px(4)) if n == 0 else (px(4), 0))     # hai thẻ cao bằng nhau
        _, _, _, body = self.card(holders[0], 'speed_first', expand=True)
        # chỉ nhận chữ số mà int() đọc được: isdecimal, không phải isdigit (isdigit nhận cả '²', int('²') báo lỗi)
        check = (self.root.register(lambda text: text == '' or (text.isdecimal() and len(text) <= 4)), '%P')
        self.speed_vars = [tk.StringVar(self.root) for _ in range(6)]          # 0: tốc độ của mình, 1-5: đối thủ
        self._tr(ttk.Label(body, style='Card.TLabel'), 'speed_mine').pack(anchor='w')
        self.speed_boxes = [ttk.Entry(body, textvariable=self.speed_vars[0], width=5, justify='center', validate='key',
                                      validatecommand=check)]
        self.speed_boxes[0].pack(anchor='w', pady=(px(2), px(8)))
        self._tr(ttk.Label(body, style='Card.TLabel'), 'speed_enemies').pack(anchor='w')
        row = ttk.Frame(body, style='CardInner.TFrame')
        row.pack(anchor='w', pady=(px(2), px(12)))
        for var in self.speed_vars[1:]:
            self.speed_boxes.append(ttk.Entry(row, textvariable=var, width=5, justify='center', validate='key', validatecommand=check))
            self.speed_boxes[-1].pack(side='left', padx=(0, px(6)))
        for var in self.speed_vars:
            var.trace_add('write', lambda *_: self.show_speed())
        self.speed_result = ttk.Label(body, style='Big.TLabel')
        self.speed_result.pack(anchor='w')
        self.speed_sure = ttk.Label(body, style='Card.TLabel')
        self.speed_sure.pack(anchor='w', pady=(px(2), 0))
        self._tr(ttk.Label(body, style='CardMuted.TLabel', justify='left', wraplength=px(470)), 'speed_note',
                 cr=f'{RANDOM_CR:g}').pack(anchor='w', pady=(px(12), 0))
        _, _, _, body = self.card(holders[1], 'speed_real', expand=True)
        row = ttk.Frame(body, style='CardInner.TFrame')
        row.pack(anchor='w', pady=(0, px(10)))
        self.h2h_btns = {}
        for side in ('a', 'b'):
            if side == 'b':                                 # hai nút là hai bên của một phép so
                ttk.Label(row, text='vs', style='CardMuted.TLabel').pack(side='left', padx=(0, px(8)))
            btn = ttk.Button(row, style='Card.TButton', compound='left', command=lambda side=side: self.choose_h2h(side))
            btn.pack(side='left', padx=(0, px(8)))
            btn.bind('<Button-3>', lambda e, side=side: self.show_hero(self.h2h[side]))      # chuột phải: chi tiết tướng
            self.h2h_btns[side] = btn
        self.h2h_head = ttk.Label(body, style='Card.TLabel', justify='left', wraplength=px(470))
        self.h2h_head.pack(anchor='w')
        self.h2h_line = ttk.Label(body, style='Card.TLabel', justify='left', wraplength=px(470))
        self.h2h_source = ttk.Label(body, style='CardMuted.TLabel', justify='left', wraplength=px(470))
        self.h2h_source.pack(anchor='w', pady=(px(12), 0))
        self.show_speed()
        self.show_h2h()

    def build_record(self, px):
        _, _, _, body = self.card(self.tab_record, 'my_account')
        row = ttk.Frame(body, style='CardInner.TFrame')
        row.pack(fill='x')
        self.account_box = ttk.Entry(row, width=36)
        self.account_box.pack(side='left')
        self.account_box.bind('<Return>', lambda e: self.load_record())
        self.server_box = ttk.Combobox(row, values=list(record.SERVERS), state='readonly', width=9, style='Card.TCombobox')
        self.server_box.bind('<<ComboboxSelected>>', lambda e: self.server_box.selection_clear())
        self.server_box.pack(side='left', padx=px(8))
        self.record_btn = self._tr(ttk.Button(row, style='Accent.TButton', command=self.load_record), 'btn_load')
        self.record_btn.pack(side='left')
        self._tr(ttk.Label(body, style='CardMuted.TLabel'), 'account_hint').pack(anchor='w', pady=(px(6), 0))
        self.record_label = ttk.Label(body, style='Card.TLabel', justify='left', wraplength=px(BOARD_W))
        self.record_label.pack(anchor='w', pady=(px(6), 0))
        account = self.cfg['account']
        self.server_box.set(next(k for k, v in record.SERVERS.items() if v == (account or {}).get('world', 'world_steam')))
        if account:
            self.account_box.insert(0, account['name'])
        _, _, _, body = self.card(self.tab_record, 'results', expand=True, pady=(px(8), 0))
        row = ttk.Frame(body, style='CardInner.TFrame')
        row.pack(fill='x', pady=(0, px(8)))
        self.record_stats = {}
        for n, (key, text) in enumerate((('all', 'all_matches'), ('first', 'when_first'), ('second', 'when_second'))):
            row.columnconfigure(n, weight=1, uniform='stats')
            self._tr(ttk.Label(row, style='CardMuted.TLabel'), text).grid(row=0, column=n, sticky='w')
            self.record_stats[key] = ttk.Label(row, style='Big.TLabel')
            self.record_stats[key].grid(row=1, column=n, sticky='w')
        row = ttk.Frame(body, style='CardInner.TFrame')
        row.pack(fill='both', expand=True)
        self.my_table = HeroTable(row, self.pictures, px, self.names, self.show_hero,
                                  (('picked', 42), ('banned', 48), ('win', 36)), 512, 300)
        self.my_table.pack(side='left', fill='y')
        self.opp_table = HeroTable(row, self.pictures, px, self.names, self.show_hero,
                                   (('met', 36), ('you_won', 52)), 512, 300)
        self.opp_table.pack(side='right', fill='y')

    def build_data(self, px):
        self.data_card, _, _, body = self.card(self.tab_data, 'match_data')        # giãn hết tab chỉ khi đang cập nhật (nhật ký)
        self.data_label = ttk.Label(body, style='Card.TLabel', justify='left')
        self.data_label.pack(anchor='w')
        self._tr(ttk.Label(body, style='CardMuted.TLabel', justify='left', wraplength=px(BOARD_W)), 'data_hint').pack(
            anchor='w', pady=(px(4), px(6)))
        self.auto_var = tk.BooleanVar(self.root, self.cfg['auto_update'])
        self.auto_switch = ttk.Checkbutton(body, variable=self.auto_var, style='Switch.TCheckbutton', command=self.toggle_auto)
        self._tr(self.auto_switch, 'auto_update', days=AUTO_DAYS).pack(anchor='w', pady=(0, px(8)))
        row = ttk.Frame(body, style='CardInner.TFrame')
        row.pack(fill='x')
        self.update_btn = ttk.Button(row, text=t('btn_update'), style='Accent.TButton', command=self.toggle_update)
        self.update_btn.pack(side='left')
        self._tr(ttk.Button(row, style='Card.TButton', command=self.open_drafts), 'btn_drafts').pack(side='left', padx=(px(8), 0))
        self.update_label = ttk.Label(body, style='CardMuted.TLabel')
        self.update_label.pack(anchor='w', pady=(px(6), 0))
        # Thanh tiến độ + nhật ký: chỉ hiện khi đang cập nhật (start_update / update_finished)
        self.update_view = ttk.Frame(body, style='CardInner.TFrame')
        self.bar = ttk.Progressbar(self.update_view, style='Run.Horizontal.TProgressbar', maximum=100)
        self.bar.pack(fill='x', pady=(px(6), px(4)))
        self.log_box = tk.Text(self.update_view, height=10, width=10, state='disabled', relief='flat', font=('Consolas', 9),
                               wrap='word', padx=px(6), pady=px(4))
        self.log_box.pack(fill='both', expand=True, pady=(px(6), 0))
        # Nâng cao: số người chơi lấy trận (mặc định đủ dùng), ngôn ngữ (chỉ khi tool chạy riêng)
        self.data_more = Expander(body, self.skin)
        self._tr(self.data_more.label, 'advanced')
        grid = ttk.Frame(self.data_more.body, style='CardInner.TFrame')
        grid.pack(fill='x')
        self._tr(ttk.Label(grid, style='Card.TLabel'), 'players_label').grid(row=0, column=0, sticky='w', padx=(0, px(6)))
        self.players_box = ttk.Combobox(grid, state='readonly', width=30, style='Card.TCombobox')
        self.players_box.bind('<<ComboboxSelected>>', self.players_chosen)
        self.players_box.grid(row=0, column=1, sticky='w')
        lang_label = self._tr(ttk.Label(grid, style='Card.TLabel'), 'lang_label')
        self.lang_box = ttk.Combobox(grid, values=list(i18n.LANGUAGES.values()), state='readonly', width=12, style='Card.TCombobox')
        self.lang_box.current(list(i18n.LANGUAGES).index(i18n.get_language()))
        self.lang_box.bind('<<ComboboxSelected>>', lambda e: self.set_language(list(i18n.LANGUAGES)[self.lang_box.current()]))
        if not self.hub:        # trong cửa sổ chung: đổi ngôn ngữ ở menu dưới Arky
            lang_label.grid(row=1, column=0, sticky='w', padx=(0, px(6)), pady=(px(6), 0))
            self.lang_box.grid(row=1, column=1, sticky='w', pady=(px(6), 0))
        self.show_players()
        self.show_data()

    # ------------------------------------------------------------ màu nền
    def apply_theme(self):
        c, s = self.palette(), self.style
        s.theme_use('clam')
        self.skin.apply(c)
        apply_base_styles(s, c, FONT)       # phần chung: '.', nhãn, khung bo góc, nút, ô nhập, viên trạng thái
        font = self.skin.font
        s.configure('Muted.TLabel', foreground=c['muted'], font=font(FONT_BODY))
        s.configure('CardMuted.TLabel', background=c['card'], foreground=c['muted'], font=font(FONT_BODY))
        s.configure('Big.TLabel', background=c['card'], foreground=c['fg'], font=font((FONT + ' Semibold', -16)))
        # đệm (15, 1) + viền focus 1 px = (16, 2) như cũ
        for kind, color in (('Accent', 'gold_fg'), ('Danger', 'accent_fg')):
            s.configure(f'{kind}.TButton', background=c['card'], foreground=c[color], padding=(15, 1), font=font(FONT_STRONG))
            s.map(f'{kind}.TButton', foreground=[('disabled', c['disabled'])])
        s.configure('TCombobox', foreground=c['fg'], padding=(6, 1))
        s.map('TCombobox', foreground=[('disabled', c['disabled']), ('readonly', c['fg'])], selectbackground=[('readonly', c['panel'])],
              selectforeground=[('readonly', c['fg'])])
        s.configure('Run.Horizontal.TProgressbar', background=c['card'], troughcolor=c['hover'], bordercolor=c['hover'], thickness=6)
        s.configure('TNotebook', background=c['bg'], bordercolor=c['bg'], tabmargins=(0, 0, 0, 0))
        s.configure('TNotebook.Tab', background=c['bg'], foreground=c['muted'], padding=(12, 3, 12, 5))
        s.map('TNotebook.Tab', foreground=[('selected', c['fg']), ('active', c['fg'])],     # tab đang chọn giữ đúng lề: chữ không nhảy
              padding=[('selected', s.configure('TNotebook.Tab', 'padding'))])
        s.layout('Bare.TNotebook.Tab', [])
        s.configure('Bare.TNotebook', background=c['bg'], bordercolor=c['bg'], tabmargins=(0, 0, 0, 0))
        s.configure('TScrollbar', background=c['card'], troughcolor=c['card'], bordercolor=c['card'], lightcolor=c['card'],
                    darkcolor=c['card'])
        self.root.configure(bg=c['bg'])
        self.log_box.configure(bg=c['panel'], fg=c['fg'], selectbackground=c['accent'], selectforeground=c['accent_fg'])
        for box in (self.players_box, self.server_box, self.lang_box, *self.context_boxes.values()):
            color_dropdown(box, c)
        self.icons.show('theme', THEME_ICON[self.cfg['theme']], tip=self.bar_tip('theme'))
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

    # ------------------------------------------------------------ ngôn ngữ
    def set_language(self, code):
        """Từ ô Ngôn ngữ, hoặc từ cửa sổ chung khi tool khác đổi ngôn ngữ."""
        self.lang_box.selection_clear()
        self.cfg['language'] = code
        if code != i18n.get_language():
            i18n.set_language(code)
            self.retranslate()
        self.lang_box.current(list(i18n.LANGUAGES).index(i18n.get_language()))
        if self.hub:
            self.hub.report(language=i18n.get_language())

    def retranslate(self):
        for widget, key, kw in self._texts:
            widget.configure(text=t(key, **kw))
        for tab, key in zip(self.tab_frames, TABS):
            self.tabs.tab(tab, text=t('tab_data_busy' if tab is self.tab_data and self.updater else 'tab_' + key))
        for key, tip in self.icons.tips.items():
            tip.text = self.bar_tip(key)
        self.show_size()
        self.first_tip.text = t('tip_first')
        self.context_tip.text = t('tip_context')
        self.show_context()
        self.update_btn.configure(text=t('btn_stop' if self.updater else 'btn_update'))
        self.hero_grid.search_label.configure(text=t('search'))
        self.hero_grid.draw()
        self.show_players()
        self.show_owned()
        self.show_speed()
        self.show_h2h()
        self.show_record()
        self.show_data()
        if self.picker and self.picker.winfo_exists():
            self.picker.destroy()
        if self.hero_win and self.hero_win.winfo_exists():
            self.hero_win.show(self.hero_win.hero)
        self.shown = None
        self.render()

    def bar_tip(self, key):
        """Chú thích nút `key` của 4 nút góc trên: việc nút sẽ làm nếu bấm lúc này (theo trạng thái đang có)."""
        c = self.cfg
        return t({'sound': 'tip_sound_turn_off' if c['sound'] else 'tip_sound_turn_on',
                  'pin': 'tip_unpin' if c['topmost'] else 'tip_pin',
                  'size': 'tip_show_all' if c['compact'] else 'tip_show_suggestions',
                  'theme': 'tip_to_light' if c['theme'] == 'dark' else 'tip_to_dark'}[key])

    def toggle_theme(self):
        self.cfg['theme'] = 'dark' if self.cfg['theme'] == 'light' else 'light'
        if self.hub:
            self.apply_theme()
            self.render()
        else:
            def _swap():
                self.apply_theme()
                self.render()
            theme_transition(self.root, _swap)

    def toggle_topmost(self):
        self.set_topmost(not self.cfg['topmost'])

    def set_topmost(self, value):
        value = bool(value)
        if value != self.cfg['topmost']:
            self.cfg['topmost'] = value
            self.apply_topmost()

    def apply_topmost(self):
        self.root.attributes('-topmost', self.cfg['topmost'])
        self.icons.show('pin', 'pin' if self.cfg['topmost'] else 'pin_off', on=self.cfg['topmost'], tip=self.bar_tip('pin'))

    def toggle_sound(self):
        self.set_sound(not self.cfg['sound'], from_hub=False)

    def set_sound(self, value, from_hub=False):
        value = bool(value)
        if from_hub and value == bool(self.cfg['sound']):
            return
        self.cfg['sound'] = value
        self.apply_sound()
        if self.hub:
            self.hub.report(sound=value)
        if not from_hub and value:
            self.chime()

    def apply_sound(self):
        self.icons.show('sound', 'bell' if self.cfg['sound'] else 'bell_off', on=self.cfg['sound'], tip=self.bar_tip('sound'))

    def chime(self, path=TURN_SOUND):
        play_file(path)                         # không bao giờ báo lỗi (thiếu file, máy không có loa)

    def toggle_compact(self):
        self.cfg['compact'] = not self.cfg['compact']
        self.apply_compact()
        self.shown = None                       # ba cặp đổi chỗ: dưới bàn draft hay cuối bảng gợi ý
        self.render()

    def show_size(self):
        """Nút thu gọn / hiện đủ theo chế độ đang dùng (biểu tượng, chú thích). Thu gọn thì ẩn cả nhóm nút liên kết (GitHub,
        Báo lỗi / Góp ý, Ủng hộ): có thêm nút Báo lỗi / Góp ý, dòng trạng thái rộng hơn phần gợi ý nên cửa sổ thu gọn rộng
        ra (đo ở 100 % và 150 %). apply_compact và retranslate cùng gọi."""
        small = self.cfg['compact']
        self.icons.show('size', 'expand' if small else 'shrink', tip=self.bar_tip('size'))
        self.icons.show_links(not small)

    def apply_compact(self):
        """Thu gọn: chỉ còn dòng trạng thái và gợi ý."""
        small, px = self.cfg['compact'], self.skin.px
        self.show_size()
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
        no = d.pick_no(side, i) if kind == 'pick' else None
        title = t(f"{'pick' if no else 'card' if kind == 'pick' else 'preban'}_{side}", no=no, n=i + 1)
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

    def context_choices(self, key):
        """[(giá trị lưu trong cài đặt, chữ hiện)] của ô hạng / luật Warfare; mục đầu là None (không rõ / không có luật)."""
        if key == 'rule':
            rules = self.adviser.rules if self.adviser else []
            return [(None, t('rule_none'))] + [(r, rule_text(r)) for r in rules]
        return [(None, t('rank_any'))] + [(g, t('grade_' + g)) for g in advisor.GRADES]

    def rule_blocked(self):
        """Một hạng đã chọn thấp hơn Champion: trận đó không có luật Warfare."""
        return any(self.cfg[k] and self.cfg[k] not in WARFARE_GRADES for k in ('my_grade', 'opp_grade'))

    def rule_now(self):
        """Luật Warfare dùng cho gợi ý (None khi rule_blocked)."""
        return None if self.rule_blocked() else self.cfg['rule']

    def show_context(self):
        """Chữ và lựa chọn đang có của ba ô hạng / luật; gọi khi dựng, khi đổi ngôn ngữ, khi có mô hình mới và khi đổi
        hạng (ô Warfare mờ đi và ghi Không có luật khi hạng thấp hơn Champion, nhưng vẫn nhớ luật đã chọn)."""
        for key, box in self.context_boxes.items():
            choices = self.context_choices(key)
            values = [value for value, _ in choices]
            now = self.rule_now() if key == 'rule' else self.cfg[key]
            box.configure(values=[text for _, text in choices])
            box.current(values.index(now) if now in values else 0)
            usable = len(choices) > 1 and (key != 'rule' or not self.rule_blocked())
            box.state(['!disabled', 'readonly'] if usable else ['disabled'])

    def context_chosen(self, key):
        box = self.context_boxes[key]
        self.cfg[key] = self.context_choices(key)[box.current()][0]
        box.selection_clear()
        if self.adviser:
            self.adviser.set_context(self.cfg['my_grade'], self.cfg['opp_grade'], self.rule_now())
        self.show_context()
        self.shown = None
        self.render()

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
                    self.note('game window: ' + self.status_line())
                else:
                    {'update': self.show_progress, 'updated': self.update_finished, 'art': self.art_finished,
                     'record': self.record_loaded, 'speed': self.h2h_loaded}[kind](*data)
        except queue.Empty:
            pass
        self.render()
        self.alert()
        self.poll_job = self.root.after(150, self.poll)

    def alert(self):
        """Âm báo khi tới lượt mình pick hoặc tới lúc ban."""
        stage = self.live.stage if self.live is not None else None
        if stage != self.heard and stage in ('my_turn', 'ban') and self.cfg['sound']:
            self.chime(TURN_SOUND if stage == 'my_turn' else BAN_SOUND)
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
                'kind': 'wait', 'title': t('no_data_title'), 'rows': [], 'note': t('no_data_note')}
            win = advisor.win_chance(self.adviser, d) if self.adviser else None
            first = {h: self.adviser.first_rate(h) for h in d.picks['opp'] if h} if self.adviser else {}
            state = (d.stage, d.first_pick, d.prebans, {s: list(d.picks[s]) for s in SIDES}, {s: list(d.held[s]) for s in SIDES},
                     dict(d.banned), turn, v, self.status, live is None, win, first)
            return state, turn, v, win, first
        state, turn, v, win, first = self.locked(look)
        if state == self.shown:
            return
        self.shown = state
        c = self.palette()
        code = self.status[0]
        color, text = (STAGES[d.stage], t('stage_' + d.stage)) if live is not None and d.stage else (STATUS[code], t('status_' + code))
        self.pill.configure(text='● ' + text, style=f'{color}.Pill.TLabel')
        if self.hub:
            self.hub.report(status=[color, text])
        detail = t('click_to_correct') if live is not None else status_text(*self.status)
        self.detail.configure(text='' if live is None and self.status[0] in ('no_game', 'hidden') else detail)     # nhãn đã nói đủ
        self.first_btn.configure(text=t('first_' + (d.first_pick or 'none')))
        self.clear_btn.state(['disabled' if live is not None else '!disabled'])
        self.locked(lambda: self.board.render(d, c, turn and turn[:2], win, first))
        self.advice_title.configure(text=v['title'])
        self.kind = v['kind']
        self.advice.render(v, c, pairs=self.cfg['compact'])
        self.pairs.render(v, c)
        if (live is not None and d.stage in ('my_turn', 'opp_turn') and d.last - d.start >= 3.0
                and any(h is None for s in SIDES for h in d.prebans[s])
                and self.art_checked_draft is not d and not self.art_busy and not self.updater):
            self.art_checked_draft = d
            self.start_art_update()
        if (live is not None and self.video is None and self.adviser is not None
                and v.get('kind') != 'wait' and v.get('rows')
                and (d.stage is not None or any(d.prebans) or any(d.picks['me']) or any(d.picks['opp']))):
            usage_stats.record('draft-helper', 'steam')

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
        self.owned_label.configure(text=t('owned_count', n=n, total=total) if n else t('owned_none'))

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

    # ------------------------------------------------------------ tốc độ
    def show_speed(self):
        """Ô Ai đi trước: tính lại sau mỗi lần gõ và khi đổi ngôn ngữ. Ô đối thủ để trống thì bỏ qua."""
        mine, *others = [int(var.get()) if var.get() and int(var.get()) > 0 else None for var in self.speed_vars]
        others = [s for s in others if s]
        if mine and others:
            self.speed_result.configure(text=t('speed_chance', pct=percent(first_chance(mine, others))), style='Big.TLabel')
        else:                                               # chưa đủ số: lời nhắc nhạt thay cho '—'
            self.speed_result.configure(text=t('speed_empty_hint'), style='CardMuted.TLabel')
        self.speed_sure.configure(text=t('speed_sure', speed=sure_first(others)) if others else '')

    def choose_h2h(self, side):
        """Bấm nút tướng a / b của ô Trong trận thật: mở cửa sổ chọn tướng như ở bàn draft."""
        other = self.h2h['b' if side == 'a' else 'a']

        def choose(code):
            self.h2h[side] = code
            self.start_h2h()
        if self.picker and self.picker.winfo_exists():
            self.picker.destroy()
        self.picker = Picker(self, t('choose_hero'), [(c, n) for c, n in self.heroes() if c != other], choose, can_clear=False,
                             can_ban=False)

    def start_h2h(self):
        """Đọc data/speed.json ở luồng riêng, kết quả về qua post / poll."""
        h = self.h2h
        h.update(got=None, error=None, busy=bool(h['a'] and h['b']))
        if h['busy']:
            threading.Thread(target=self.fetch_h2h, args=(h['a'], h['b']), daemon=True).start()
        self.show_h2h()

    def fetch_h2h(self, a, b):
        """Chạy ở luồng riêng."""
        try:
            if os.path.exists(self.speed_file):
                table = load_table(self.speed_file)
                got, matches, days, error = head_to_head(table, a, b), table['matches'], table['days'], None
            else:
                got, matches, days, error = None, None, None, 'data_none'
        except Exception:
            log_error(traceback.format_exc())
            got, matches, days, error = None, None, None, 'h2h_error'
        self.post('speed', (a, b, got, matches, days, error))

    def h2h_loaded(self, a, b, got, matches, days, error):
        h = self.h2h
        if (a, b) != (h['a'], h['b']):             # đã đổi tướng trong lúc đếm: kết quả của lần mới sẽ tới sau
            return
        h.update(busy=False, got=got, error=error, matches=matches, days=days)     # lỗi: không còn số liệu nên bỏ dòng nguồn
        self.show_h2h()

    def show_h2h(self):
        """Ô Trong trận thật theo self.h2h: gọi khi chọn tướng, khi có kết quả và khi đổi ngôn ngữ."""
        h, px = self.h2h, self.skin.px
        name = lambda code: self.names.get(code, code)
        for side, btn in self.h2h_btns.items():
            code = h[side]
            btn.configure(text=name(code) if code else t('choose_hero'), image=self.pictures.icon(code, px(28)) if code else '')
        got, a, b = h['got'], name(h['a']), name(h['b'])
        head, line = '', ''
        if not (h['a'] and h['b']):
            head = t('h2h_hint')
        elif h['busy']:
            head = t('h2h_loading')
        elif h['error']:
            head = t(h['error'])
        elif got['n'] < MIN_PAIR:                 # speed.json chỉ giữ cặp có đủ trận
            head = t('h2h_few', n=MIN_PAIR)
        else:
            # Ghi cả hai bên: trận hai tướng bằng thanh lượt không thuộc bên nào, nên chỉ ghi phần của b thì người đọc lấy
            # 100% trừ đi và tưởng đó là phần của a
            n = got['n']
            head = t('h2h_ahead', a=a, b=b, pct=percent(got['b_ahead'] / n), pct_a=percent(got['a_ahead'] / n), n=number(n))
            x = round((got['ratio'] - 1) * 100) if got['ratio'] else 0
            if x >= 100:                # thanh lượt cũng ghi bằng %, nên 'cao hơn khoảng 107%' đọc như vượt 100%: ghi 'gấp 2.1 lần'
                line = t('h2h_times', a=a, b=b, k=f"{got['ratio']:.1f}")
            else:
                line = t('h2h_same', a=a, b=b) if x == 0 else t('h2h_faster' if x > 0 else 'h2h_slower', a=a, b=b, x=abs(x))
            if got['ties']:
                line = t('h2h_ties', pct=percent(got['ties'] / n)) + '\n' + line
        self.h2h_head.configure(text=head, style='Big.TLabel' if line else 'Card.TLabel')
        self.h2h_line.configure(text=line)
        if line:
            self.h2h_line.pack(anchor='w', pady=(px(4), 0), after=self.h2h_head)
        else:
            self.h2h_line.pack_forget()
        days = h['days']                            # khoảng ngày của các trận; speed.json cũ không có
        period = {'start': day_text(days[0]), 'end': day_text(days[-1])} if days else {}
        self.h2h_source.configure(text=t('h2h_source_days' if days else 'h2h_source', matches=number(h['matches']), **period)
                                  if h['matches'] else '')

    # ------------------------------------------------------------ thành tích của mình
    def tab_changed(self, _=None):
        if self.record_late and self.tabs.select() == str(self.tab_record):
            self.show_record()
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
        self.record_label.configure(text=t('record_loading'))
        threading.Thread(target=self.fetch_record, args=(account, world), daemon=True).start()

    def fetch_record(self, account, world):
        """Chạy ở luồng riêng."""
        try:
            got, error = record.load(account, world, self.record_db), None
        except record.AccountError as e:
            got, error = None, str(e)
        except Exception:
            log_error(traceback.format_exc())
            got, error = None, t('record_no_answer')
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
        if self.tabs.select() != str(self.tab_record):     # tab ẩn: vẽ khi mở tab, đổi màu / ngôn ngữ không phải chờ
            self.record_late = True
            return
        self.record_late = False
        account, c = self.cfg['account'], self.palette()
        s = record.summary(account['no'], account['world'], self.record_db) if account else None
        rate = lambda n, won: t('record_rate', rate=f'{won / n:.0%}', won=number(won), n=number(n)) if n else t('no_matches')
        for key, label in self.record_stats.items():
            label.configure(text=NO_DATA if not s else rate(s['games'], s['won']) if key == 'all' else rate(*s[key]),
                            foreground=c['muted'] if not s else '')     # chưa có số: gạch dài chữ mờ, không như số thật
        if s:
            text = t('record_saved', games=number(s['games']), start=day_text(s['days'][0]), end=day_text(s['days'][1]))
            if self.season:
                text += t('record_season', **self.season)
            self.record_label.configure(text=text)
        elif account:
            self.record_label.configure(text=t('record_none'))

        def win(h):
            if not h['fought']:
                return NO_DATA, 'muted'
            return f"{h['won'] / h['fought']:.0%}", ('fg', 'ok', 'bad')[record.verdict(h['won'], h['fought'], s['won'] / s['games'])]
        mine = [(h['hero'], [(str(h['picked']), 'fg'), (f"{1 - h['fought'] / h['picked']:.0%}", 'muted'), win(h)])
                for h in (s['heroes'] if s else ())]
        hard = [(h['hero'], [(str(h['fought']), 'fg'), win(h)]) for h in (s['opponents'] if s else ())]
        self.my_table.render(t('your_heroes'), mine, c, t('mine_empty'))
        self.opp_table.render(t('hardest'), hard, c, t('hardest_empty', n=record.MIN_MET))

    # ------------------------------------------------------------ dữ liệu trận
    def show_data(self):
        if self.adviser:
            m = self.adviser.m
            learned = datetime.datetime.fromtimestamp(os.path.getmtime(advisor.MODEL))
            self.data_label.configure(text=t('data_summary', matches=f"{int(m['matches']):,}", start=day_text(m['days'][0]),
                                             end=day_text(m['days'][1]), when=f'{day_text(learned.date())}, {learned:%H:%M}'))
        else:
            self.data_label.configure(text=t('data_none'))

    def show_players(self):
        self.players_box.configure(values=[t('players', n=number(n), minutes=m) for n, m in PLAYERS.items()])
        self.players_box.current(list(PLAYERS).index(self.cfg['players']))

    def players_chosen(self, _=None):
        self.cfg['players'] = list(PLAYERS)[self.players_box.current()]
        self.players_box.selection_clear()

    def toggle_auto(self):
        self.cfg['auto_update'] = self.auto_var.get()
        slide_switch(self.auto_switch, self.cfg['auto_update'])       # núm trượt như công tắc của các tool khác
        if self.updater and self.updater.auto and not self.cfg['auto_update']:
            self.toggle_update()

    def auto_check(self):
        """Tự cập nhật dữ liệu trận khi bật tự cập nhật; ảnh tướng mới thì kiểm mỗi ngày dù tắt tự cập nhật (nhẹ, ~2 giây), để
        tướng mới ra vẫn nhận ra được ở pick và pre-ban."""
        self.auto_job = self.root.after(AUTO_NEXT, self.auto_check)
        if self.updater or self.live is not None:
            return
        state, now = load_update(self.update_state), datetime.datetime.now()
        if self.cfg['auto_update'] and not self.auto_off and update_due(state, now):
            self.start_update(auto=True)
        elif not self.art_busy and art_due(state, now):
            self.start_art_update()

    def start_art_update(self):
        """Kiểm nhanh ảnh tướng mới ở nền (art.py, ~2 giây) để không phải chờ đợt cập nhật dữ liệu 3 ngày."""
        self.art_busy = True
        threading.Thread(target=self._run_art_update, daemon=True).start()

    def _run_art_update(self):
        try:
            new = art.update(log=lambda text: None)
        except Exception as e:
            self.post('art', (None, str(e)))
            return
        self.post('art', (new, None))

    def art_finished(self, new, error):
        self.art_busy = False
        if error is not None:
            self.note('art check failed: ' + error)
            return
        state = load_update(self.update_state)
        state['art'] = datetime.datetime.now()
        save_update(state, self.update_state)
        self.note(f'art check: {new} new pictures')
        if new:
            self.use_new_art()

    def use_new_art(self):
        """Nạp lại tên tướng, ảnh giao diện và ảnh nhận diện sau khi có ảnh tướng mới, không cắt ngang trận đang draft."""
        if self.live is not None:
            self.root.after(5000, self.use_new_art)
            return
        self.names.update(art.hero_names())
        self.info.update(art.hero_info())
        self.pictures.cache = {k: v for k, v in self.pictures.cache.items() if k[0] not in ('icon', 'card')}
        self.hero_grid.set_heroes(self.heroes())
        self.shown = None
        if self.watcher:
            self.watcher.stopping.set()
            self.start_watcher()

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
        self.tabs.tab(self.tab_data, text=t('tab_data_busy'))
        self.log_box.configure(state='normal')
        self.log_box.delete('1.0', 'end')
        self.log_box.configure(state='disabled')
        self.update_btn.configure(text=t('btn_stop'), style='Danger.TButton')
        self.players_box.state(['disabled'])
        self.data_card.pack_configure(expand=True)
        self.update_view.pack(fill='both', expand=True, after=self.update_label)
        self.updater = Updater(self.post, self.cfg['players'], state['since'], auto)
        self.updater.start()

    def show_progress(self, percent, text):
        if percent is not None:
            self.bar.configure(value=percent)
        self.note('update: ' + text)
        self.update_label.configure(text=text)
        self.log_box.configure(state='normal')
        self.log_box.insert('end', text + '\n')
        self.log_box.see('end')
        self.log_box.configure(state='disabled')

    def update_finished(self, ok, text):
        self.updater = None
        self.tabs.tab(self.tab_data, text=t('tab_data'))
        self.show_progress(100 if ok else 0, text)
        self.update_view.pack_forget()          # dòng kết quả vẫn hiện ở update_label
        self.data_card.pack_configure(expand=False)
        self.update_btn.configure(text=t('btn_update'), style='Accent.TButton')
        self.update_btn.state(['!disabled'])
        self.players_box.state(['!disabled', 'readonly'])
        if self.cfg['sound'] and (ok or text != t('update_stopped')):     # tự bấm Dừng: không kêu (người dùng đang ở máy)
            play_sound(ok)                      # xong: done.wav, dừng vì lỗi: error.wav
        if ok:
            now = datetime.datetime.now()
            save_update({'since': None, 'finished': now, 'art': now}, self.update_state)
            self.use_new_data()

    def use_new_data(self):
        """Đổi sang mô hình mới, tướng mới và ảnh mẫu mới, nhưng không cắt ngang một trận đang draft."""
        if self.live is not None:
            self.root.after(5000, self.use_new_data)
            return
        self.names.update(art.hero_names())
        self.info.update(art.hero_info())
        self.items = art.item_names()
        self.adviser = self.advice.adviser = self.pairs.adviser = self.load_adviser()
        self.hero_grid.set_heroes(self.heroes())
        self.show_context()
        self.shown = None
        self.show_owned()
        self.show_data()
        self.start_h2h()                            # dữ liệu trận mới: đếm lại
        if self.watcher:
            self.watcher.stopping.set()
        self.start_watcher()

    def open_drafts(self):
        os.makedirs(watch.OUT, exist_ok=True)
        os.startfile(watch.OUT)

    # ------------------------------------------------------------ báo lỗi, góp ý
    def open_report(self, kind):
        """Mục Báo lỗi ('bug') / Góp ý ('idea') trong menu của nút con bọ ở góc trên: cửa sổ chung của Arkysuite (report.py),
        theo màu nền và ngôn ngữ đang dùng."""
        return report.open_report(self.root, kind, self.report_ctx, self.skin.colors, i18n.get_language())

    def note(self, text):
        """Thêm một dòng vào nhật ký của lần chạy này (báo lỗi: các dòng log cuối; chỉ giữ report.LOG_LINES dòng mới nhất)."""
        self.notes.append(f'{datetime.datetime.now():%H:%M:%S} {text}')

    def status_line(self):
        """Tình trạng cửa sổ game bằng mã (tiếng Anh): 'ok (1920 x 1080)', 'no_game'... Không ghi tên video hay lời báo lỗi."""
        code, value = self.status
        return code + (' ({} x {})'.format(*value) if isinstance(value, tuple) else '')

    def report_details(self):
        """Các dòng riêng của Draft Helper trong phần thông tin kỹ thuật (tiếng Anh). Tài khoản chỉ ghi có / chưa và server,
        không bao giờ ghi tên hay mã số (report_names: chỗ nào khác còn nhắc tới cũng bị che)."""
        c, account, m = self.cfg, self.cfg['account'], self.adviser and self.adviser.m
        data = 'none'
        if m:
            learned = datetime.datetime.fromtimestamp(os.path.getmtime(advisor.MODEL))
            data = f"{number(int(m['matches']))} matches, {m['days'][0]} to {m['days'][1]}, learned {learned:%Y-%m-%d %H:%M}"
        server = account and next((k for k, v in record.SERVERS.items() if v == account['world']), '?')
        return [('Compact', 'on' if c['compact'] else 'off'), ('Automatic update', 'on' if c['auto_update'] else 'off'),
                ('Match data', data), ('Account', f'set (server: {server})' if account else 'not set'),
                ('Game window', self.status_line())]

    def report_names(self):
        """Tên và mã số tài khoản của người chơi (đã lưu, và điều đang gõ ở tab My record): báo lỗi che thành <player>."""
        account, typed = self.cfg['account'] or {}, self.account_box.get().strip()
        found = None
        try:
            found = record.parse_account(typed)[0] if typed else None
        except ValueError:          # '²', '٣'...: isdigit() nhận mà int() không đổi được; vẫn che tên, mã số đã lưu và điều đang gõ
            pass
        return [str(x) for x in (account.get('name'), account.get('no'), typed, found) if x]

    def report_files(self, pictures):
        """Phần file của báo lỗi (report.make_zip gọi ở luồng riêng: không đụng tới Tk): cuối logs/app_error.log, các cài đặt
        trong REPORT_SETTINGS (report.settings_text); người chơi tích thì thêm ảnh và draft.json của REPORT_DRAFTS lượt draft
        mới nhất (ảnh có tên của cả hai người chơi)."""
        cfg = {k: v for k, v in dict(self.cfg).items() if v is not None}        # ngôn ngữ None (theo Windows): (not set)
        path = os.path.join(tempfile.gettempdir(), 'Arkysuite-draft-helper-settings.txt')
        with open(path, 'w', encoding='utf-8') as f:
            f.write(report.settings_text(cfg, REPORT_SETTINGS, {'theme': list(PALETTES), 'language': list(i18n.LANGUAGES)}) + '\n')
        files = [('logs/app_error.log', os.path.join(LOGS, 'app_error.log'), True), ('settings.txt', path, True)]
        if pictures and os.path.isdir(self.drafts):
            folders = [name for name in sorted(os.listdir(self.drafts), reverse=True)     # tên thư mục là ngày giờ: mới trước
                       if os.path.isdir(os.path.join(self.drafts, name))]
            for name in folders[:REPORT_DRAFTS]:
                folder = os.path.join(self.drafts, name)
                files += [(f'drafts/{name}/{file}', os.path.join(folder, file), file == 'draft.json')
                          for file in sorted(os.listdir(folder)) if file.endswith('.jpg') or file == 'draft.json']
        return files

    # ------------------------------------------------------------ đóng
    def close(self):
        """Trả về False nếu người dùng chọn không đóng."""
        if self.updater:
            if not self.updater.auto and not (self.hub and self.hub.gone) and not messagebox.askyesno(
                    APP_TITLE, t('close_updating'), parent=self.root):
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


def report_error(exc, val, tb, app=None):
    """Lỗi trong giao diện: pythonw không có console, nên ghi ra file. `app`: cửa sổ đã dựng xong (main gắn vào); lần đầu
    trong lần chạy này hỏi có muốn báo lỗi không (report.ask_after_error; Có: cửa sổ Báo lỗi kèm lỗi này). Các lần sau, khi
    đang đọc một lượt draft trong game (không bật thêm cửa sổ hỏi giữa lúc draft), hoặc chưa có cửa sổ: hộp thoại như cũ."""
    log_error(''.join(traceback.format_exception(exc, val, tb)), val)
    try:
        asked = app is not None and report.ask_after_error(app.root, app.report_ctx, app.skin.colors, i18n.get_language(),
                                                           ''.join(traceback.format_exception_only(exc, val)).strip())
    except Exception:                               # chính phần báo lỗi cũng lỗi: ghi lại (lỗi gần nhất vẫn là lỗi gốc), báo như cũ
        log_error(traceback.format_exc(), val)
        asked = False
    if not asked:
        messagebox.showerror(APP_TITLE, t('error_details', error=repr(val)))


def first_start():
    """Bản .exe: chép dữ liệu đi kèm (mới hơn bản đang có) ra thư mục dữ liệu, và tải ảnh tướng ở lần mở đầu tiên."""
    for name in ('assets/heroes.json', 'assets/items.json', 'data/model.npz', 'data/gear.json', 'data/speed.json'):
        src, dst = os.path.join(HERE, name), os.path.join(art.DATA, *name.split('/'))
        if not os.path.exists(src):                 # bản build chưa kèm file này
            continue
        if not os.path.exists(dst) or os.path.getmtime(src) > os.path.getmtime(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            if dst == advisor.MODEL:                # dữ liệu đi kèm còn mới thì chưa cần tự cập nhật
                save_update({'since': None, 'finished': datetime.datetime.fromtimestamp(os.path.getmtime(src)), 'art': None})
    done = os.path.join(art.ART, 'complete')
    if not os.path.exists(done):
        def show(part):
            EmbeddedRoot._send({'status': ['warn', t('first_start', part=part)]})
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
    # chỉ chạy một cửa sổ; đã có thì đưa cửa sổ đó lên trước (kể cả khi nó đang ẩn)
    mutex = single_instance('Local\\E7DraftHelper', APP_TITLE, visible_only=False)
    if not mutex:
        return
    i18n.set_language(os.environ.get('ARKYSUITE_LANGUAGE') or load_settings()['language'] or i18n.detect())     # cho lần mở đầu
    if art.DATA != HERE:
        first_start()
    root = EmbeddedRoot(*a.embed) if a.embed else tk.Tk()
    root.report_callback_exception = report_error
    window = App(root, a.video, a.speed, os.path.join(LOGS, 'video_drafts') if a.video else watch.OUT)
    root.report_callback_exception = lambda exc, val, tb: report_error(exc, val, tb, window)     # đã có cửa sổ: mời báo lỗi
    root.mainloop()


if __name__ == '__main__':
    main()
