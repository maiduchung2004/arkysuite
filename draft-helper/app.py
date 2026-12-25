"""python app.py --video match.mp4 --speed 4    replay a full-screen recording of the game"""
import argparse
import collections
import ctypes
import datetime
import importlib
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

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared'))

READ_THREADS = 4


def limit_threads(threads):
    """Call before numpy is imported: OpenBLAS preallocates memory per thread and reads the environment only
    then. The variables are restored so the data update can use all threads."""
    before = os.environ.get('OPENBLAS_NUM_THREADS')
    os.environ['OPENBLAS_NUM_THREADS'] = str(threads)
    try:
        importlib.import_module('numpy')
    finally:
        if before is None:
            del os.environ['OPENBLAS_NUM_THREADS']
        else:
            os.environ['OPENBLAS_NUM_THREADS'] = before
    cv2 = importlib.import_module('cv2')
    cv2.setNumThreads(min(threads, cv2.getNumThreads()))


limit_threads(READ_THREADS)
import advisor
import art
import doubts
import error_reports
import gamewin
import i18n
import mask
import record
import report
import run_records
import screens
import stove
import support
import usage_stats
import vision
import watch
from hub_link import TOOL_SIZE, VERSION, EmbeddedRoot, single_instance
from i18n import t
from numfmt import NO_DATA, number, percent
from speed import MIN_PAIR, RANDOM_CR, SPEED, first_chance, head_to_head, load_table, sure_first
from tracker import GUARD, SIDES, Draft, same_match, same_turn, time_left, time_low
from ui_style import (BTN_GAP, CARD_PAD, FONT_BODY, FONT_STRONG, INFO_GAP, MARGIN, PALETTES, THEME_ICON, TITLE_GAP, Expander,
                      IconBar, Skin, Tip, apply_base_styles, color_dropdown, dark_title_bar, flash_taskbar, info_button, on_screen, play_file, play_sound, slide_switch,
                      theme_transition, title_note)
from watch import status_text
from widgets import (BOARD_W, FONT, LARGE, STRONG, TIP_W, Board, Glow, HeroDetails, HeroGrid, HeroTable, Pairs, Pictures, Strip,
                     Suggestions)

APP_TITLE = 'Draft Helper'
HERE = os.path.dirname(os.path.abspath(__file__))
LOGS = os.path.join(art.DATA, 'logs')
SETTINGS = os.path.join(art.DATA, 'settings.json')
TURN_SOUND = os.path.join(HERE, 'assets', 'turn.wav')
BAN_SOUND = os.path.join(HERE, 'assets', 'ban.wav')
LOW_SOUND = os.path.join(HERE, 'assets', 'low_time.wav')
CALLS = {'my_turn': (TURN_SOUND, 'accent'), 'ban': (BAN_SOUND, 'warn')}
FLASHES = 3
DEFAULTS = {'theme': 'dark', 'topmost': True, 'compact': False, 'auto_compact': False, 'sound': True, 'auto_update': True, 'players': 1000, 'pos': None, 'account': None,
            'language': None,
            'my_grade': None, 'opp_grade': None, 'rule': None, 'source': 'steam', 'ask_pictures': True}
MATCH_KEYS = ('opp_grade', 'rule')
RANK_GRADE = {'silver': 'gold', 'master': 'master'}
WARFARE_GRADES = advisor.GRADES[:advisor.GRADES.index('champion') + 1]
RULE_TEXT = {'rta_cs_heal_shield_up_desc': 'rule_heal_shield', 'rta_cs_dodge_down_desc': 'rule_dodge_down',
             'rta_cs_resist_up_50_desc': 'rule_resist_50', 'rta_cs_soulburn_dmg_up_desc': 'rule_soulburn',
             'rta_cs_soul_gain_10_desc': 'rule_soul_10', 'rta_cs_shield_lv_60_desc': 'rule_shield_60'}
UPDATE_STATE = os.path.join(art.DATA, 'data', 'update.json')
AUTO_DAYS, ART_DAYS, RESUME_DAYS, STALE_DAYS = 3, 1, 7, 7
AUTO_FIRST, AUTO_NEXT = 60_000, 1_800_000
STAGES = {'my_turn': 'accent', 'opp_turn': 'muted', 'ban': 'warn', 'ready': 'ok'}
STATUS = {'loading': 'muted', 'idle': 'muted', 'no_game': 'muted', 'hidden': 'warn', 'bad_size': 'warn', 'ok': 'ok', 'video': 'accent', 'ended': 'muted',
          'error': 'bad', 'emu_wait': 'muted', 'emu_adb_off': 'warn', 'iphone_wait': 'muted', 'iphone_setup': 'warn'}
PLAYERS = {300: 15, 1000: 40, 2000: 80}
SOURCES = gamewin.source_names()
FIRST_STATUS = {'steam': 'no_game', 'emulator': 'emu_wait', 'iphone': 'iphone_wait'}
DRAFT_FOLDER_END = {'iphone': '-iphone'}
TABS = ('draft', 'heroes', 'speed', 'record', 'data')
TITLE_STYLES = {'opp_pick': 'Opp.Section.TLabel', 'ban': 'Ban.Section.TLabel'}
HELP = (('col_picked', 'tip_col_picked'), ('col_banned', 'tip_col_banned'), ('col_win', 'tip_col_win'), ('col_ban_risk', 'tip_col_ban_risk'),
        ('sample_low', 'help_sample'), ('help_reason', 'help_reason_text'), ('card_pairs', 'help_pairs_text'),
        ('col_threat', 'tip_col_threat'), ('replies_title', 'tip_col_replies'), ('final_ban', 'tip_col_win_after'),
        ('prepare_title', 'help_prepare_text'), ('win_chance', 'tip_win'), ('help_first', 'tip_first_rate'), ('help_details', 'help_details_text'),
        ('help_source', 'help_source_text'))
RUN_SETTINGS = ('source', 'my_grade', 'opp_grade', 'rule', 'ask_pictures', 'auto_update', 'players', 'auto_compact', 'sound')
SOURCE_GAME = {'steam': 'Steam', 'emulator': 'BlueStacks', 'iphone': 'iPhone'}
REPORT_SETTINGS = ('topmost', 'compact', 'auto_compact', 'auto_update', 'players', 'ask_pictures')
NEXT_AFTER = 180.0
SAME_TURN = 60.0
HELP_W, HELP_GAP = 470, 28
DETAIL_W, COMPACT_DETAIL_W = 330, 190
OFFER_AFTER = 360.0
OFFER_ERROR_MS = 10_000
QUIET_READS, QUIET_FRESH = 2, 3.0
OFFER_PAD = (16, 4, 16, 4)
WHY_TEXT = {'first': 'why_unread', 'conflict': 'why_weak'}


def load_settings(path=SETTINGS):
    """Check types before table lookups: a list or dict makes `in` raise (unhashable), and 1000.0 == 1000 lets a
    float pass `in` and break later (--players 1000.0)."""
    try:
        with open(path, encoding='utf-8') as f:
            got = json.load(f)
    except (OSError, ValueError):
        got = {}
    got = got if isinstance(got, dict) else {}
    pos, account = got.get('pos'), got.get('account')
    word = lambda x, table: type(x) is str and x in table
    good = {'theme': word(got.get('theme'), PALETTES), 'topmost': type(got.get('topmost')) is bool,
            'compact': type(got.get('compact')) is bool, 'auto_compact': type(got.get('auto_compact')) is bool, 'sound': type(got.get('sound')) is bool,
            'auto_update': type(got.get('auto_update')) is bool, 'ask_pictures': type(got.get('ask_pictures')) is bool,
            'players': type(got.get('players')) is int and got.get('players') in PLAYERS,
            'pos': isinstance(pos, list) and len(pos) == 2 and all(type(x) is int for x in pos),
            'account': isinstance(account, dict) and type(account.get('no')) is int and 0 < account['no'] < 2 ** 63
            and type(account.get('name')) is str and word(account.get('world'), record.SERVERS.values()),
            'language': word(got.get('language'), i18n.LANGUAGES),
            'source': word(got.get('source'), SOURCES),
            'my_grade': word(got.get('my_grade'), advisor.GRADES), 'opp_grade': word(got.get('opp_grade'), advisor.GRADES),
            'rule': type(got.get('rule')) is str and 0 < len(got['rule']) <= 80}
    return {k: got[k] if good[k] else v for k, v in DEFAULTS.items()}


def save_settings(cfg, path=SETTINGS):
    report.write_json(path, cfg)


def load_update(path=UPDATE_STATE):
    """finished = last completed update; since = --since mark of an unfinished run, else None;
    art = last check for new hero art."""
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
    since = state['since']
    if since and now - since < datetime.timedelta(days=RESUME_DAYS):
        return since
    return now - datetime.timedelta(hours=stove.REFRESH_HOURS)


def day_text(iso):
    return datetime.date.fromisoformat(str(iso)).strftime(t('date')).lstrip('0')


_last_error = ''


def log_error(text, error=None):
    """error: the exception; by default the one being handled (so call inside an except block)."""
    global _last_error
    _last_error = report.short_error(error if error is not None else sys.exc_info()[1]) or text.strip()
    os.makedirs(LOGS, exist_ok=True)
    with open(os.path.join(LOGS, 'app_error.log'), 'a', encoding='utf-8') as f:
        f.write(f'--- {datetime.datetime.now():%Y-%m-%d %H:%M:%S} Arkysuite {VERSION}\n{text}\n')


class Watcher(threading.Thread):
    """`rec` exists only after the templates are built. settings: text for the first log line. earlier: deque of lines from
    before this run. why: the reason of a stop, set it before `stopping`."""

    def __init__(self, out, post, video=None, speed=1.0, source='steam', looks=watch.LOOKS, ask_pictures=True, settings='', earlier=()):
        super().__init__(daemon=True)
        self.looks, self.ask_pictures = looks, ask_pictures and not video and source != 'iphone'
        self.out, self.post, self.video, self.speed = out, post, video, speed
        self.source = source
        self.rec, self.stopping = None, threading.Event()
        self.settings, self.earlier, self.why = settings, earlier, 'stopped'
        self.run_log = watch.WatchLog(LOGS)

    def run(self):
        run_log, started, end = self.run_log, time.monotonic(), None
        run_log.begin(VERSION, 'Video' if self.video else SOURCE_GAME[self.source], i18n.get_language(), self.settings)
        while self.earlier:
            run_log.trace(f'before this run: {self.earlier.popleft()}')
        try:
            rec = watch.Recorder(self.out, log=lambda text: None, looks=self.looks, version=VERSION, ask_pictures=self.ask_pictures,
                                 kept=lambda *got: self.post('doubts', got), trace=run_log.trace)
            self.rec = rec
            rec.doubts.enabled = self.ask_pictures
            try:
                if self.video:
                    self.post_status('video', os.path.basename(self.video))
                    watch.watch_video(rec, self.video, self.stopping, self.speed)
                    self.post_status('ended', os.path.basename(self.video))
                else:
                    watch.watch_game(rec, self.post_status, self.stopping, self.source, run_log.trace)
            finally:
                rec.close()
            end = ('stopped', self.why) if self.stopping.is_set() else ('done', 'video_ended')
        except Exception as e:
            log_error(traceback.format_exc())
            run_log.log(status_text('error', getattr(e, 'strerror', None) or e), 'error')
            run_log.trace_crash(e)
            end = 'failed', type(e).__name__
            self.post_status('error', str(e))
        finally:
            rec = self.rec
            run_log.trace_end(*(end or ('failed', 'exit')), time.monotonic() - started,
                              **({'drafts': rec.drafts, 'reads': rec.reads, 'slowest_read': f'{rec.slowest:.2f}s'} if rec else {}))

    def post_status(self, code, value):
        self.post('watch_status', (self, code, value))

    @property
    def draft(self):
        return self.rec.tracker.draft if self.rec else None

    @property
    def lobby(self):
        return self.rec.lobby if self.rec else None


class Updater(threading.Thread):
    """Runs its processes one after another at low priority so the game does not stutter."""

    def __init__(self, post, players, since, auto=False, trace=lambda text: None):
        super().__init__(daemon=True)
        self.post, self.players, self.auto, self.trace = post, players, auto, trace
        self.proc, self.stopped = None, False
        self.steps = [(t('step_art'), ['art.py'], 0, 3),
                      (t('step_matches'), ['stove.py', '--players', str(players), '--since', since.isoformat(timespec='seconds')], 3, 92),
                      (t('step_learn'), ['train.py'], 92, 100)]

    def progress(self, line, low, high):
        m = re.match(r'(\d+) players, \d+ matches', line)
        return low + (high - low) * min(1, int(m.group(1)) / self.players) if m else None

    def run(self):
        frozen = getattr(sys, 'frozen', False)
        python = [sys.executable, '--run'] if frozen else [os.path.join(os.path.dirname(sys.executable), 'python.exe'), '-u']
        self.trace(f"update start {'auto' if self.auto else 'by hand'} players={self.players}")
        try:
            for text, command, low, high in self.steps:
                if self.stopped:
                    break
                self.post('update', (low, text))
                started, last = time.monotonic(), ''
                self.proc = subprocess.Popen([*python, ('draft-helper/' if frozen else '') + command[0], *command[1:]], cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                             text=True, encoding='utf-8', errors='replace',
                                             creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS)
                if self.stopped:
                    self.proc.kill()
                with self.proc:
                    for line in self.proc.stdout:
                        self.post('update', (self.progress(line, low, high), line.rstrip()))
                        last = line.strip() or last
                self.trace(f'update step {command[0]} exit={self.proc.returncode} after={time.monotonic() - started:.0f}s last: {last}')
                if self.proc.returncode and not self.stopped:
                    raise RuntimeError(t('step_failed', step=text))
            self.trace(f"update {'stopped' if self.stopped else 'done'}")
            self.post('updated', (not self.stopped, t('update_stopped') if self.stopped else t('update_done')))
        except Exception as e:
            self.trace(f'update failed: {type(e).__name__}')
            self.post('updated', (False, str(e)))

    def stop(self):
        self.stopped = True
        if self.proc and self.proc.poll() is None:
            self.proc.kill()


def rule_text(code):
    if code in RULE_TEXT:
        return t(RULE_TEXT[code])
    return code.removeprefix('rta_cs_').removesuffix('_desc').replace('_', ' ').capitalize()


class Picker(tk.Toplevel):
    """choose(value): hero code, None = clear the slot, 'ban' = mark banned, 'not_banned' = remove the mark.
    ban: value of the ban button ('ban' / 'not_banned'), None = no button."""

    def __init__(self, app, title, heroes, choose, can_clear=False, ban=None, guesses=()):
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
        self.grid_ = HeroGrid(box, app.pictures, px, heroes, self._done, app.show_hero, columns=6, rows=4, info=app.info,
                              guesses=guesses)
        self.grid_.pack(fill='both', expand=True)
        if can_clear:
            ttk.Button(self.grid_.bar, text=t('btn_clear'), style='Card.TButton', command=lambda: self._done(None)).pack(side='right')
        if ban:
            ttk.Button(self.grid_.bar, text=t('btn_mark_banned' if ban == 'ban' else 'btn_not_banned'), style='Card.TButton',
                       command=lambda: self._done(ban)).pack(side='right', padx=px(BTN_GAP))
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


class SideWindow(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.withdraw()
        self.resizable(False, False)
        self.transient(app.root)
        self.app = app
        self.box = ttk.Frame(self, style='CardInner.TFrame', padding=app.skin.px(12))
        self.box.pack(fill='both', expand=True)
        self.bind('<Escape>', lambda e: self.destroy())
        self.build()
        self.update_idletasks()
        self.geometry('+{}+{}'.format(*self._beside()))

    def _beside(self):
        root, gap, width = self.app.root, self.app.skin.px(16), self.winfo_reqwidth()
        for x in (root.winfo_rootx() + root.winfo_width() + gap, root.winfo_x() - width - gap):
            if on_screen((x, root.winfo_y())) and on_screen((x + width - 101, root.winfo_y())):
                return x, root.winfo_y()
        x, y = root.winfo_rootx() + gap, root.winfo_y() + 3 * gap
        while on_screen((x - gap, y)) and not on_screen((x + width - 101, y)):
            x -= gap
        return x, y

    def present(self, title):
        app = self.app
        self.title(title)
        self.configure(bg=app.palette()['card'])
        self.attributes('-topmost', app.cfg['topmost'])
        dark_title_bar(self, app.cfg['theme'] == 'dark')
        self.deiconify()
        self.lift()


class HeroWindow(SideWindow):
    def build(self):
        self.hero = None
        self.details = HeroDetails(self.box, self.app.pictures, self.app.skin.px, self.show)
        self.details.pack()

    def show(self, hero):
        app, self.hero = self.app, hero
        name = app.names.get(hero, hero)
        self.details.render(hero, name, app.adviser and app.adviser.details(hero), app.names, app.items, app.palette(),
                            app.why_suggested(hero))
        self.present(name)


class HelpWindow(SideWindow):
    def build(self):
        self.labels, px, half = [], self.app.skin.px, (len(HELP) + 1) // 2
        for start in (0, half):
            column = ttk.Frame(self.box, style='CardInner.TFrame')
            column.pack(side='left', anchor='n', padx=(px(HELP_GAP) if start else 0, 0))
            for n, (heading, text) in enumerate(HELP[start:start + half]):
                for key, style, gap in ((heading, 'Strong.TLabel', 10 if n else 0), (text, 'CardMuted.TLabel', 2)):
                    label = ttk.Label(column, style=style, justify='left', wraplength=px(HELP_W))
                    label.pack(anchor='w', pady=(px(gap) if gap else 0, 0))
                    self.labels.append((label, key))
        self.write()

    def write(self):
        for label, key in self.labels:
            kw = {'enough': advisor.MIN_DETAIL, 'least': advisor.MIN_PAIR} if key == 'help_sample' else {}
            label.configure(text=t(key, **kw).replace('\n', ' '))

    def show(self):
        self.write()
        self.present(t('help_title'))


class App:
    def __init__(self, root, video=None, speed=1.0, out=watch.OUT, settings=SETTINGS, owned=advisor.OWNED, record_db=record.DB,
                 update_state=UPDATE_STATE, start=True, speed_file=SPEED):
        self.root, self.settings_path, self.owned_path = root, settings, owned
        self.video = video
        self.record_db, self.update_state, self.speed_file = record_db, update_state, speed_file
        self.cfg = load_settings(settings)
        self.saved_cfg = dict(self.cfg)
        self.compact, self.auto_compacted, self.tab_before, self.followed = self.cfg['compact'], False, None, None
        self.count_use = usage_stats.for_run('draft-helper')
        self.ended, self.ended_context, self.size_chosen, self.shrink_due = None, {}, False, False
        self.view = {'rows': []}
        self.last_draft, self.page, self.next_at, self.ticked = None, None, None, []
        self.lobby_seen, self.lobby_board, self.context_before = None, None, {}
        self.grade_chosen, self.ended_chosen = self.cfg['opp_grade'] is not None, False
        self.grade_read = None
        self.looks_path = os.path.join(os.path.dirname(os.path.abspath(settings)), 'data', 'doubt_looks.json')
        self.offer_at, self.offer, self.offer_message = None, [], ''
        self.speeds, self.summary = None, None
        self.hub = root if isinstance(root, EmbeddedRoot) else None
        if self.hub:
            self.cfg['theme'], self.hub.on_theme = self.hub.theme, self.set_theme
            self.cfg['language'], self.hub.on_language = self.hub.language or self.cfg['language'], self.set_language
            if self.hub.sound is not None:
                self.cfg['sound'] = self.hub.sound
            if self.hub.topmost is not None:
                self.cfg['topmost'] = self.hub.topmost
            self.hub.on_sound = lambda v: self.set_sound(v, from_hub=True)
            self.hub.on_topmost = self.set_topmost
            self.hub.on_active = self.set_active
            self.hub.report(sound=bool(self.cfg['sound']))
        self.active = True
        i18n.set_language(self.cfg['language'] or i18n.detect())
        self._texts = []
        self.msgs = queue.Queue()
        self.make_watcher = lambda: Watcher(out + DRAFT_FOLDER_END.get(self.cfg['source'], ''), self.post, video, speed, self.cfg['source'],
                                            self.looks_path, self.cfg['ask_pictures'], self.run_settings(), self.unlogged)
        self.unlogged, self.logged_cfg, self.advised = collections.deque(maxlen=50), self.run_cfg(), None
        self.restart_pending = False
        self.watcher, self.updater, self.picker, self.hero_win, self.help_win = None, None, None, None, None
        self.kind, self.time_shown = None, ('', False)
        self.record_fresh, self.record_busy, self.season = False, False, None
        self.record_late = False
        self.h2h = {'a': None, 'b': None, 'busy': False, 'got': None, 'error': None, 'matches': None, 'days': None}
        self.warm_job, self.auto_job, self.auto_off, self.art_busy = None, None, False, False
        self.art_checked_draft = None
        self.status, self.shown, self.save_job = ('loading', None), None, None
        self.board_draft = self.next_board = self.empty_board()
        self.drafts, self.notes = out, collections.deque(maxlen=report.LOG_LINES)
        self.report_ctx = {'tool': APP_TITLE, 'key': 'draft-helper', 'version': VERSION,
                           'data': os.path.dirname(os.path.abspath(settings)), 'details': self.report_details,
                           'last_error': lambda: _last_error, 'log_tail': lambda: '\n'.join(self.notes),
                           'make_file': self.report_files, 'theme': lambda: self.cfg['theme'],
                           'load_shots': self.recorded_shots, 'shots_extra': self.shots_extra, 'shots_done': self.shots_done,
                           'busy': lambda: self.live is not None, 'latest': report.latest_known, 'names': self.report_names}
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
        self.info = art.hero_info() if os.path.exists(art.HEROES) else {}
        self.owned = self.read_owned()
        self.adviser = self.load_adviser()
        self.build()
        self.apply_theme()
        self.load_facts()
        root.protocol('WM_DELETE_WINDOW', self.close)
        if start:
            self.warm_job = root.after(100, self.warm_icons)
            self.start_watcher()
            if not video:
                self.auto_job = root.after(AUTO_FIRST, self.auto_check)
        self.poll()

    def post(self, kind, data):
        self.msgs.put((kind, data))

    def save_cfg(self):
        """An opponent rank read by the tool is not saved: a saved rank counts as the user's choice on the next start.
        A failed write is only logged; the next change writes again."""
        now, before = self.run_cfg(), self.logged_cfg
        if now != before:
            self.logged_cfg = now
            self.trace('settings changed: ' + ', '.join(f'{k}={v}' for k, v in now.items() if v != before[k]))
        cfg = dict(self.cfg)
        if not self.grade_chosen and cfg['opp_grade'] == self.grade_read:
            cfg['opp_grade'] = None
        if cfg == self.saved_cfg:
            return
        try:
            save_settings(cfg, self.settings_path)
        except OSError:
            log_error(traceback.format_exc())
        else:
            self.saved_cfg = cfg

    def run_cfg(self):
        return {key: self.cfg[key] for key in RUN_SETTINGS}

    def run_settings(self):
        values = self.run_cfg()
        try:
            m = self.adviser and self.adviser.m
            values.update(my_heroes=len(self.owned) or 'all', my_record='set' if self.cfg['account'] else 'not set', heroes=len(self.names),
                          match_data=f"{m['days'][0]}..{m['days'][1]} ({int(m['matches'])} matches)" if m else 'none',
                          learned=f'{self.model_time:%Y-%m-%d %H:%M}' if self.model_time else 'none')
        except Exception as e:
            values['more'] = f'failed: {type(e).__name__}'
        return ', '.join(f'{key}={value}' for key, value in values.items())

    @property
    def run_log(self):
        run_log = getattr(self.watcher, 'run_log', None)
        return run_log if getattr(run_log, 'running', None) is True else None

    def trace(self, text):
        """Any thread. Text without a running log waits for the next one with its own time; a function (a line that computes
        something) is only for the match being watched and does not wait."""
        run_log = self.run_log
        if run_log:
            run_log.trace(text)
        elif not callable(text):
            self.unlogged.append(f'{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {text}')

    def palette(self):
        return PALETTES[self.cfg['theme']]

    @staticmethod
    def empty_board():
        d = Draft(0)
        d.correct('first_pick', 'me')
        return d

    def heroes(self):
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
            self.model_time = None
            return None
        self.model_time = datetime.datetime.fromtimestamp(os.path.getmtime(advisor.MODEL))
        adviser = advisor.Advisor(owned=self.owned)
        adviser.set_context(self.cfg['my_grade'], self.cfg['opp_grade'], self.rule_now())
        adviser.set_record(self.summary)
        adviser.set_speeds(self.speeds)
        return adviser

    def load_facts(self):
        threading.Thread(target=self.fetch_facts, args=(self.cfg['account'],), daemon=True).start()

    def fetch_facts(self, account):
        """Runs on a worker thread. A missing or broken file means that part has no data."""
        def read(load):
            try:
                return load()
            except Exception:
                log_error(traceback.format_exc())
        speeds = read(lambda: load_table(self.speed_file)) if os.path.exists(self.speed_file) else None
        summary = read(lambda: record.summary(account['no'], account['world'], self.record_db)) if account else None
        self.post('facts', (account, speeds, summary))

    def facts_loaded(self, account, speeds, summary):
        self.speeds = speeds
        if account == self.cfg['account']:
            self.summary = summary
        self.use_facts()

    def use_facts(self):
        if self.adviser:
            self.adviser.set_record(self.summary)
            self.adviser.set_speeds(self.speeds)
        self.show_used()

    def stop_watcher(self):
        self.restart_pending = False
        if self.watcher is not None:
            self.watcher.why = 'tool_left'
            self.watcher.stopping.set()
            self.watcher = None

    def set_active(self, active):
        self.active = bool(active)
        if not self.active:
            if not self.in_match:
                self.stop_watcher()
                self.status = ('idle', None)
                self.render()
        elif not self.video and (self.watcher is None or self.watcher.stopping.is_set()):
            self.start_watcher()

    def start_watcher(self, why='restarted'):
        """why: the reason the running watcher stops, for its log."""
        self.status = ('loading', None)
        if self.watcher and self.watcher.is_alive():
            self.restart_pending = True
            self.watcher.why = why
            self.watcher.stopping.set()
            return
        self.restart_pending = False
        self.watcher = self.make_watcher()
        self.watcher.start()

    def change_source(self):
        source = self.source_var.get()
        if self.video or self.live is not None or source not in SOURCES:
            self.source_var.set(self.cfg['source'])
            return
        if source == self.cfg['source']:
            return
        self.cfg['source'] = source
        self.save_cfg()
        self.status = (FIRST_STATUS[source], None)
        if self.watcher:
            self.start_watcher('source_changed')
        self.render()

    def build(self):
        px = self.skin.px
        main = ttk.Frame(self.root, padding=self.skin.pad(MARGIN))
        main.pack(fill='both', expand=True)
        self.head = head = ttk.Frame(main)
        head.pack(fill='x', pady=(0, px(4)))
        self.pill = ttk.Label(head, style='muted.Pill.TLabel')
        self.pill.pack(side='left')
        self.detail = ttk.Label(head, style='Muted.TLabel')
        self.detail.pack(side='left', padx=px(8))
        self.options_row = ttk.Frame(main)
        self.auto_compact_var = tk.BooleanVar(self.root, self.cfg['auto_compact'])
        self.auto_compact_switch = self._tr(ttk.Checkbutton(self.options_row, variable=self.auto_compact_var, command=self.toggle_auto_compact,
                                                            style='Bar.Switch.TCheckbutton'), 'auto_compact')
        self.auto_compact_switch.pack(side='right')
        self.auto_compact_tip = Tip(self.auto_compact_switch, t('tip_auto_compact'))
        if not self.video:
            track = ttk.Frame(self.options_row, style='SegTrack.TFrame', padding=px(2))
            track.pack(side='left')
            self.source_var = tk.StringVar(self.root, self.cfg['source'])
            self.source_buttons = [
                self._tr(ttk.Radiobutton(track, variable=self.source_var, value=source, width=9,
                                         style='Seg.TRadiobutton', command=self.change_source), 'source_' + source)
                for source in SOURCES
            ]
            for button in self.source_buttons:
                button.pack(side='left')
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
        for widget in (self.root, self.tabs):
            for keys, step in (('<Control-Tab>', 1), ('<Control-Shift-Tab>', -1)):
                widget.bind(keys, lambda e, step=step: self.turn_tab(step))

    def turn_tab(self, step):
        if not self.compact:
            self.tabs.select((self.tabs.index('current') + step) % len(TABS))
            self.root.focus_set()
        return 'break'

    def _tr(self, widget, key, **kw):
        self._texts.append((widget, key, kw))
        widget.configure(text=t(key, **kw))
        return widget

    def card(self, parent, key, **pack):
        """Returns (frame, title row, title label, body). key '' = the tool sets the title itself."""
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
        self.draft_left = ttk.Frame(self.tab_draft)
        self.draft_left.pack(side='left', fill='y')
        self.draft_card, head, _, body = self.card(self.draft_left, 'card_draft')
        self.clear_btn = self._tr(ttk.Button(head, style='Card.TButton', command=self.clear_board), 'btn_clear')
        self.clear_btn.pack(side='right')
        self.first_btn = ttk.Button(head, style='Card.TButton', command=self.first_menu)
        self.first_btn.pack(side='right', padx=px(BTN_GAP))
        self.first_tip = Tip(self.first_btn, t('tip_first'))
        row = ttk.Frame(body, style='CardInner.TFrame')
        row.pack(fill='x', pady=(0, px(10)))
        self.context_boxes = {}
        for key, label, width, r, c in (('my_grade', 'my_rank', 14, 0, 0), ('opp_grade', 'opp_rank', 14, 0, 2),
                                         ('rule', 'warfare', 26, 1, 0)):
            self._tr(ttk.Label(row, style='Card.TLabel'), label).grid(row=r, column=c, sticky='w', padx=(px(10) if c else 0, px(4)),
                                                                      pady=(px(4) if r else 0, 0))
            box = ttk.Combobox(row, state='readonly', width=width, style='Card.TCombobox')
            box.bind('<<ComboboxSelected>>', lambda e, key=key: self.context_chosen(key))
            box.grid(row=r, column=c + 1, columnspan=3 if r else 1, sticky='ew', pady=(px(4) if r else 0, 0))
            self.context_boxes[key] = box
        for c in (1, 3):
            row.columnconfigure(c, weight=1, uniform='context')
        self.context_tip = Tip(row, t('tip_context'))
        self.board = Board(body, self.pictures, px, self.names, self.edit, lambda key: self.show_hero(self.hero_at(key)))
        self.board.pack()
        self.show_context()
        self.pairs_card, _, _, body = self.card(self.draft_left, 'card_pairs')
        self.pairs = Pairs(body, self.pictures, px, self.adviser, self.take, self.show_hero)
        self.pairs.pack(fill='both', expand=True)
        self.advice_card, head, self.advice_title, body = self.card(self.tab_draft, '', side='left', expand=True,
                                                                    padx=(px(8), 0))
        self.help_btn = info_button(head, self.skin, self.show_help, i18n.get_language)
        self.help_btn.pack(side='left', padx=(px(INFO_GAP), 0))
        self.hint = self._tr(title_note(head), 'right_click_hint')
        self.hint_place = self.hint.pack_info()
        self.time_label = ttk.Label(head, style='Strong.TLabel')
        self.time_tip = Tip(self.time_label, t('tip_time_left'), wrap=px(TIP_W))
        self.page_var = tk.StringVar(self.root)
        self.page_row = ttk.Frame(head, style='SegTrack.TFrame', padding=px(2))
        for page in ('last', 'next'):
            self._tr(ttk.Radiobutton(self.page_row, variable=self.page_var, value=page, style='Seg.TRadiobutton',
                                     command=self.page_chosen), 'after_' + page).pack(side='left')
        ttk.Frame(head, style='CardInner.TFrame', height=self.page_row.winfo_reqheight()).pack(side='left')
        self.glow = Glow(self.advice_card, self.skin)
        self.strip = Strip(body, self.pictures, px, self.edit, lambda key: self.show_hero(self.hero_at(key)))
        self.advice = Suggestions(body, self.pictures, px, self.adviser, self.take, self.show_hero, self.items,
                                  on_ban=lambda side, card: self.correct(('banned', side), card))
        self.advice.pack(anchor='w')
        self.build_offer(px)

    def build_offer(self, px):
        self.offer_card = ttk.Frame(self.tab_draft, style='Card.TFrame', padding=self.skin.pad(OFFER_PAD))
        self.offer_never = self._tr(ttk.Button(self.offer_card, style='Card.TButton', command=self.never_ask), 'btn_never_ask')
        self.offer_never.pack(side='right')
        self.offer_view = self._tr(ttk.Button(self.offer_card, style='Card.TButton', command=self.view_pictures), 'btn_view_pictures')
        self.offer_view.pack(side='right', padx=px(BTN_GAP))
        self.offer_label = ttk.Label(self.offer_card, style='Card.TLabel', justify='left')
        self.offer_label.pack(side='left', fill='x', expand=True)

    def build_heroes(self, px):
        _, head, self.owned_label, body = self.card(self.tab_heroes, '', expand=True)
        self.tick_btns = {}
        for key, on in (('untick', False), ('tick', True)):
            self.tick_btns[key] = ttk.Button(head, style='Card.TButton', command=lambda on=on: self.own_all(on))
            self.tick_btns[key].pack(side='right', padx=(px(BTN_GAP), 0))
        self.hero_grid = HeroGrid(body, self.pictures, px, self.heroes(), self.toggle_owned, self.show_hero,
                                  lambda code: code in self.owned, rows=4, columns=11, lazy=True, info=self.info,
                                  on_filter=self.show_tick_buttons)
        self.hero_grid.pack(fill='both', expand=True)

    def build_speed(self, px):
        holders = [ttk.Frame(self.tab_speed) for _ in range(2)]
        for n, holder in enumerate(holders):
            self.tab_speed.columnconfigure(n, weight=1, uniform='speed')
            holder.grid(row=0, column=n, sticky='nsew', padx=(0, px(4)) if n == 0 else (px(4), 0))
        _, _, _, body = self.card(holders[0], 'speed_first', expand=True)
        check = (self.root.register(lambda text: text == '' or (text.isdecimal() and len(text) <= 4)), '%P')
        self.speed_vars = [tk.StringVar(self.root) for _ in range(6)]
        self._tr(ttk.Label(body, style='Card.TLabel'), 'speed_mine').pack(anchor='w')
        self.speed_boxes = [ttk.Entry(body, textvariable=self.speed_vars[0], width=5, justify='right', validate='key',
                                      validatecommand=check)]
        self.speed_boxes[0].pack(anchor='w', pady=(px(2), px(8)))
        self._tr(ttk.Label(body, style='Card.TLabel'), 'speed_enemies').pack(anchor='w')
        row = ttk.Frame(body, style='CardInner.TFrame')
        row.pack(anchor='w', pady=(px(2), px(12)))
        for var in self.speed_vars[1:]:
            self.speed_boxes.append(ttk.Entry(row, textvariable=var, width=5, justify='right', validate='key', validatecommand=check))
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
            if side == 'b':
                ttk.Label(row, text='vs', style='CardMuted.TLabel').pack(side='left', padx=(0, px(8)))
            btn = ttk.Button(row, style='Card.TButton', compound='left', command=lambda side=side: self.choose_h2h(side))
            btn.pack(side='left', padx=(0, px(8)))
            btn.bind('<Button-3>', lambda e, side=side: self.show_hero(self.h2h[side]))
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
        _, head, _, body = self.card(self.tab_record, 'results', expand=True, pady=(px(8), 0))
        self.used_btn = ttk.Button(head, style='Card.TButton', command=self.tick_used)
        self.used_label = ttk.Label(head, style='CardMuted.TLabel')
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
        self.data_card, _, _, body = self.card(self.tab_data, 'match_data')
        self.data_label = ttk.Label(body, style='Card.TLabel', justify='left')
        self.data_label.pack(anchor='w')
        self._tr(ttk.Label(body, style='CardMuted.TLabel', justify='left', wraplength=px(BOARD_W)), 'data_hint').pack(
            anchor='w', pady=(px(4), px(6)))
        self.auto_var = tk.BooleanVar(self.root, self.cfg['auto_update'])
        self.auto_switch = ttk.Checkbutton(body, variable=self.auto_var, style='Switch.TCheckbutton', command=self.toggle_auto)
        self._tr(self.auto_switch, 'auto_update', days=AUTO_DAYS).pack(anchor='w', pady=(0, px(8)))
        self.ask_var = tk.BooleanVar(self.root, self.cfg['ask_pictures'])
        self.ask_switch = ttk.Checkbutton(body, variable=self.ask_var, style='Switch.TCheckbutton', command=self.toggle_ask)
        self._tr(self.ask_switch, 'ask_pictures_switch').pack(anchor='w', pady=(0, px(8)))
        row = ttk.Frame(body, style='CardInner.TFrame')
        row.pack(fill='x')
        self.update_btn = ttk.Button(row, text=t('btn_update'), style='Accent.TButton', command=self.toggle_update)
        self.update_btn.pack(side='left')
        self._tr(ttk.Button(row, style='Card.TButton', command=self.open_drafts), 'btn_drafts').pack(side='left', padx=(px(8), 0))
        self.update_label = ttk.Label(body, style='CardMuted.TLabel')
        self.update_label.pack(anchor='w', pady=(px(6), 0))
        self.update_view = ttk.Frame(body, style='CardInner.TFrame')
        self.bar = ttk.Progressbar(self.update_view, style='Run.Horizontal.TProgressbar', maximum=100)
        self.bar.pack(fill='x', pady=(px(6), px(4)))
        pane = self.skin.pane(self.update_view, 'Card.Pane.TFrame')
        pane.pack(fill='both', expand=True, pady=(px(6), 0))
        self.log_box = tk.Text(pane, height=10, width=10, state='disabled', relief='flat', font=('Consolas', 9),
                               wrap='word', padx=px(4), pady=px(2), highlightthickness=0)
        self.log_box.pack(fill='both', expand=True)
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
        if not self.hub:
            lang_label.grid(row=1, column=0, sticky='w', padx=(0, px(6)), pady=(px(6), 0))
            self.lang_box.grid(row=1, column=1, sticky='w', pady=(px(6), 0))
        self.show_players()
        self.show_data()

    def apply_theme(self):
        c, s = self.palette(), self.style
        s.theme_use('clam')
        self.skin.apply(c)
        apply_base_styles(s, c, FONT)
        font = self.skin.font
        s.configure('Muted.TLabel', foreground=c['muted'], font=font(FONT_BODY))
        s.configure('CardMuted.TLabel', background=c['card'], foreground=c['muted'], font=font(FONT_BODY))
        for name, size in (('Big', LARGE), ('Strong', STRONG)):
            s.configure(f'{name}.TLabel', background=c['card'], foreground=c['fg'], font=font((FONT + ' Semibold', -size)))
        s.configure('Low.Strong.TLabel', foreground=c['warn'])
        s.configure('Opp.Section.TLabel', foreground=c['opp'])
        s.configure('Ban.Section.TLabel', foreground=c['warn'])
        s.configure('Bar.Switch.TCheckbutton', background=c['bg'])
        s.map('Bar.Switch.TCheckbutton', background=[('active', c['bg'])])
        for kind, color in (('Accent', 'gold_fg'), ('Danger', 'accent_fg')):
            s.configure(f'{kind}.TButton', background=c['card'], foreground=c[color], padding=(15, 1), font=font(FONT_STRONG))
            s.map(f'{kind}.TButton', foreground=[('disabled', c['disabled'])])
        s.configure('TCombobox', foreground=c['fg'], padding=(6, 1))
        s.map('TCombobox', foreground=[('disabled', c['disabled']), ('readonly', c['fg'])], selectbackground=[('readonly', c['panel'])],
              selectforeground=[('readonly', c['fg'])])
        s.configure('Run.Horizontal.TProgressbar', background=c['card'], troughcolor=c['hover'], bordercolor=c['hover'], thickness=6)
        s.configure('TNotebook.Tab', background=c['bg'], foreground=c['muted'], padding=(12, 3, 12, 5))
        s.map('TNotebook.Tab', foreground=[('selected', c['fg']), ('active', c['fg'])],
              padding=[('selected', s.configure('TNotebook.Tab', 'padding'))])
        s.layout('Bare.TNotebook.Tab', [])
        s.configure('TScrollbar', background=c['card'], troughcolor=c['card'], bordercolor=c['card'], lightcolor=c['card'],
                    darkcolor=c['card'])
        self.root.configure(bg=c['bg'])
        self.log_box.configure(bg=c['panel'], fg=c['fg'], selectbackground=c['accent'], selectforeground=c['accent_fg'])
        for box in (self.players_box, self.server_box, self.lang_box, *self.context_boxes.values()):
            color_dropdown(box, c)
        self.icons.show('theme', THEME_ICON[self.cfg['theme']], tip=self.bar_tip('theme'))
        self.hero_grid.draw(c)
        self.show_record()
        self.redraw_windows()
        self.shown = None
        self.apply_topmost()
        self.apply_sound()
        self.apply_compact()
        self.show_owned()
        dark_title_bar(self.root, self.cfg['theme'] == 'dark')
        if self.hub:
            self.hub.report(theme=self.cfg['theme'])

    def redraw_windows(self):
        if self.hero_win and self.hero_win.winfo_exists():
            self.hero_win.show(self.hero_win.hero)
        if self.help_win and self.help_win.winfo_exists():
            self.help_win.show()

    def show_help(self):
        if not (self.help_win and self.help_win.winfo_exists()):
            self.help_win = HelpWindow(self)
        self.help_win.show()

    def set_theme(self, theme):
        if theme != self.cfg['theme']:
            self.toggle_theme()

    def set_language(self, code):
        self.lang_box.selection_clear()
        self.cfg['language'] = code
        self.save_cfg()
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
        self.time_tip.text = t('tip_time_left')
        self.auto_compact_tip.text = t('tip_auto_compact')
        self.show_context()
        self.update_btn.configure(text=t('btn_stop' if self.updater else 'btn_update'))
        self.hero_grid.search_label.configure(text=t('search'))
        self.hero_grid.draw()
        self.show_players()
        self.show_owned()
        self.show_used()
        self.show_speed()
        self.show_h2h()
        self.show_record()
        self.show_data()
        self.show_offer()
        if self.picker and self.picker.winfo_exists():
            self.picker.destroy()
        self.redraw_windows()
        self.shown = None
        self.render()

    def bar_tip(self, key):
        c = self.cfg
        return t({'sound': 'tip_sound_turn_off' if c['sound'] else 'tip_sound_turn_on',
                  'pin': 'tip_unpin' if c['topmost'] else 'tip_pin',
                  'size': 'tip_show_all' if self.compact else 'tip_show_suggestions',
                  'theme': 'tip_to_light' if c['theme'] == 'dark' else 'tip_to_dark'}[key])

    def toggle_theme(self):
        self.cfg['theme'] = 'dark' if self.cfg['theme'] == 'light' else 'light'
        self.save_cfg()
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
            self.save_cfg()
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
        self.save_cfg()
        self.apply_sound()
        if self.hub:
            self.hub.report(sound=value)
        if not from_hub and value:
            self.chime()

    def apply_sound(self):
        self.icons.show('sound', 'bell' if self.cfg['sound'] else 'bell_off', on=self.cfg['sound'], tip=self.bar_tip('sound'))

    def chime(self, path=TURN_SOUND):
        play_file(path)

    def toggle_compact(self):
        self.auto_compacted = self.shrink_due = False
        self.size_chosen = self.live is not None or self.ended is not None
        self.cfg['compact'] = not self.compact
        self.save_cfg()
        self.set_compact(self.cfg['compact'])

    def set_compact(self, compact):
        self.compact = compact
        self.apply_compact()
        self.shown = None
        self.render()

    def toggle_auto_compact(self):
        self.cfg['auto_compact'] = self.auto_compact_var.get()
        self.save_cfg()

    def follow_draft(self):
        """Window sizes set by auto-compact are not saved. A match re-read after a lost picture is the same match:
        restore opponent rank and Warfare rule, and keep a size the user chose."""
        live, before = self.live, self.followed
        if live is not before:
            self.followed, self.shrink_due = live, live is not None
            if before is not None:
                self.ended = before
                self.ended_context = {key: self.cfg[key] for key in MATCH_KEYS if self.cfg[key]}
                self.forget_opponent()
                self.draft_over(before)
            if live is not None:
                self.count_use = usage_stats.for_run('draft-helper')
                self.show_page(None)
                for _, color in CALLS.values():
                    self.glow.prepare(color)
            if live is None and self.auto_compacted:
                self.auto_compacted = False
                self.set_compact(False)
                self.tabs.select(self.tab_before)
        if live is None:
            return
        if self.ended is not None:
            same = self.locked(lambda: same_match(self.ended, live))
            if same is not None:
                self.settle_match(same)
        if self.shrink_due and (self.ended is None or not self.size_chosen):
            self.shrink_due = False
            if self.cfg['auto_compact'] and not self.compact and not self.size_chosen:
                self.auto_compacted, self.tab_before = True, self.tabs.select()
                self.set_compact(True)

    def draft_over(self, d):
        """Only add ticks to a list that already has heroes: an empty list means suggest every hero. An interrupted
        match ticks nothing. A match with no picks is skipped, keeping the last match and the filled-in pre-bans."""
        if not any(d.count(s) for s in SIDES):
            if self.last_draft:
                self.show_page('next')
            else:
                self.board_draft = self.next_board
            return
        over = d.stage in ('ban', 'ready') or all(d.picks[s][4] for s in SIDES)
        d.stage, d.stage_since = 'ready' if over else None, d.last - advisor.BAN_SETTLE
        self.ticked = self.own(filter(None, d.picks['me'])) if over and self.owned and not self.video else []
        self.last_draft, self.next_board = d, self.empty_board()
        self.next_at = time.monotonic() + NEXT_AFTER
        self.show_page('last')

    def show_page(self, page):
        """page: 'last' = last match, 'next' = pre-ban for the next match, None = following a match."""
        self.page, self.shown = page, None
        if page:
            self.board_draft = self.last_draft if page == 'last' else self.next_board
            self.page_var.set(page)
        self.show_corner()

    def show_corner(self):
        for widget in (self.page_row, self.time_label, self.hint):
            widget.pack_forget()
        if self.page:
            self.page_row.pack(side='right')
        elif self.time_shown[0]:
            self.time_label.pack(side='right')
        else:
            self.hint.pack(**self.hint_place)

    def show_time(self, left, low):
        """left: seconds, None = hide; low: my turn is almost out and picks are not complete."""
        clock = '' if left is None else f'{left // 60}:{left % 60:02d}'
        text = clock and t('time_almost_up' if low else 'time_left', clock=clock)
        if (text, low) == self.time_shown:
            return
        moved, self.time_shown = bool(text) != bool(self.time_shown[0]), (text, low)
        self.time_label.configure(text=text, style='Low.Strong.TLabel' if low else 'Strong.TLabel')
        if moved:
            self.show_corner()

    def page_chosen(self):
        self.next_at = None
        if self.picker and self.picker.winfo_exists():
            self.picker.destroy()
        self.show_page(self.page_var.get())
        self.render()

    def turn_page(self):
        if self.page == 'last' and self.next_at and time.monotonic() >= self.next_at and not (self.picker and self.picker.winfo_exists()):
            self.next_at = None
            self.show_page('next')

    def settle_match(self, same):
        self.grade_chosen |= bool(same and self.ended_chosen)
        old, live = self.ended, self.live

        def go_on():
            if same and same_turn(old, live):
                live.turn = old.turn
        self.locked(go_on)
        if same and self.ended_context:
            self.cfg.update(self.ended_context)
            self.use_context()
        elif not same and self.shrink_due:
            self.size_chosen = False
        self.ended, self.ended_context = None, {}

    def show_size(self):
        """Compact also hides the link buttons: with the report button they made the status row wider than the
        suggestions (measured at 100% and 150%). apply_compact and retranslate both call this."""
        small = self.compact
        self.icons.show('size', 'expand' if small else 'shrink', tip=self.bar_tip('size'))
        self.icons.show_links(not small)

    def apply_compact(self):
        small, px = self.compact, self.skin.px
        self.show_size()
        self.detail.configure(wraplength=px(COMPACT_DETAIL_W if small else DETAIL_W))
        self.advice.set_compact(small)
        if small:
            self.tabs.select(self.tab_draft)
            self.options_row.pack_forget()
            self.draft_left.pack_forget()
            self.strip.pack(before=self.advice, anchor='w', pady=(0, px(8)))
            self.advice_card.pack_configure(padx=0)
        else:
            self.options_row.pack(fill='x', pady=(0, px(4)), after=self.head)
            self.strip.pack_forget()
            self.draft_left.pack(side='left', fill='y', before=self.advice_card)
            self.advice_card.pack_configure(padx=(px(8), 0))
        self.show_offer()
        self.tabs.configure(style='Bare.TNotebook' if small else 'TNotebook')
        self.root.update_idletasks()
        self.tabs.configure(height=self.tab_draft.winfo_reqheight(), width=self.tab_draft.winfo_reqwidth())
        self.root.minsize(*((1, 1) if small else (px(TOOL_SIZE[0]), px(TOOL_SIZE[1]))))
        if self.hub:
            self.hub.report(compact=small)

    @property
    def live(self):
        return self.watcher.draft if self.watcher else None

    @property
    def lobby(self):
        return getattr(self.watcher, 'lobby', None) if self.live is None else None

    @property
    def in_match(self):
        return self.live is not None or self.lobby is not None

    def follow_lobby(self):
        lobby, before = self.lobby, self.lobby_seen
        if lobby is not before:
            self.lobby_seen = lobby
            if self.live is not None:
                chosen = self.lobby_board.fixed.get('first_pick')
                if chosen:
                    self.locked(lambda: self.live.correct('first_pick', chosen))
            elif before is not None:
                self.forget_lobby()
            if lobby is not None:
                self.context_before = {key: self.cfg[key] for key in MATCH_KEYS}
                self.grade_chosen = self.cfg['opp_grade'] is not None
                self.ended, self.ended_context, self.size_chosen = None, {}, False
                self.lobby_board = Draft(0)
                self.lobby_board.upcoming = True
                self.next_at = None
                self.show_page(None)
                self.board_draft = self.lobby_board
        if lobby is not None:
            self.lobby_board.label_first = lobby.first_pick
        self.use_rank()

    def forget_lobby(self):
        self.cfg.update(self.context_before)
        self.grade_chosen = self.cfg['opp_grade'] is not None
        self.use_context()
        if self.last_draft:
            self.show_page('next')
        else:
            self.board_draft = self.next_board

    def use_rank(self):
        """The user's own choice always wins, including 'not chosen' and choices made before a lost picture."""
        rank = getattr(self.live or self.lobby, 'rank', None)
        if rank is None or self.grade_chosen or (self.ended is not None and self.ended_chosen):
            return
        if self.cfg['opp_grade'] != RANK_GRADE.get(rank):
            self.cfg['opp_grade'] = self.grade_read = RANK_GRADE.get(rank)
            self.use_context()

    def locked(self, action):
        """Runs action() while the screen-reading thread is not in the middle of a read."""
        rec = self.watcher and self.watcher.rec
        if not rec:
            return action()
        with rec.lock:
            return action()

    def recorder(self):
        return self.watcher.rec if self.watcher else None

    def correct(self, key, value):
        d, rec = self.board_draft, self.recorder()

        def change():
            if d.folder or d.upcoming:
                cell = doubts.corrected_cell(key)
                self.trace(lambda: f'corrected {doubts.cell_name(key)}: read={doubts.tool_value(d, cell)} set={value}')
            d.correct(key, value)
            if d.folder:
                watch.write_draft(d, self.names)
            if rec:
                rec.doubts.corrected(d, key)
            else:
                doubts.fill(d, key)
        self.locked(change)
        self.render()

    def clear_board(self):
        if not self.in_match:
            self.board_draft = self.next_board = self.empty_board()
            if self.page:
                self.next_at = None
                self.show_page('next')
            self.render()

    def first_menu(self):
        d = self.board_draft
        from_game = self.in_match or self.page == 'last'
        self.first_var = tk.StringVar(self.root, d.fixed.get('first_pick', 'auto') if from_game else d.first_pick)
        menu = support.popup_menu(self.first_btn, self.palette())
        for choice in (('auto', *SIDES) if from_game else SIDES):
            menu.add_radiobutton(label=t('first_' + choice), variable=self.first_var, value=choice,
                                 command=lambda choice=choice: self.choose_first(choice))
        support.show_menu(menu, self.first_btn)

    def choose_first(self, choice):
        self.correct('first_pick', None if choice == 'auto' else choice)

    def taken(self, key):
        """Both sides may pre-ban the same hero."""
        d = self.board_draft
        cells = {('pick', s, i): d.picks[s][i] for s in SIDES for i in range(5)}
        cells.update({('preban', s, i): d.prebans[s][i] for s in SIDES for i in range(2)
                      if key[0] == 'pick' or s == key[1]})
        return {hero for k, hero in cells.items() if hero and k != key}

    def hero_at(self, key):
        kind, side, i = key
        return (self.board_draft.picks if kind == 'pick' else self.board_draft.prebans)[side][i]

    def edit(self, key):
        kind, side, i = key
        d = self.board_draft
        now = self.hero_at(key)
        no = d.pick_no(side, i) if kind == 'pick' else None
        title = t(f"{'pick' if no else 'card' if kind == 'pick' else 'preban'}_{side}", no=no, n=i + 1)
        taken = self.taken(key)

        def choose(value):
            if self.board_draft is not d:
                return
            if value == 'ban':
                self.correct(('banned', side), i)
            elif value == 'not_banned':
                self.correct(('not_banned', side, i), True)
            else:
                self.correct(key, value)
                if value and kind == 'preban' and not now:
                    self.edit_next_preban(key)
        if self.picker and self.picker.winfo_exists():
            self.picker.destroy()
        ban = None if kind == 'preban' or i == GUARD else 'not_banned' if d.banned[side] == i else 'ban' if now else None
        guesses = [c for c in self.shown_codes(self.locked(lambda: d.guesses(key))) if c not in taken and c != now]
        heroes = sorted(((c, n) for c, n in self.heroes() if c not in taken),
                        key=lambda x: guesses.index(x[0]) if x[0] in guesses else len(guesses))
        self.picker = Picker(self, title, heroes, choose, can_clear=bool(now), ban=ban, guesses=guesses)

    def edit_next_preban(self, key):
        slots = [('preban', s, i) for s in SIDES for i in range(2)]
        after = slots.index(key) + 1
        slot = next((k for k in slots[after:] + slots[:after] if not self.hero_at(k)), None)
        if slot:
            self.edit(slot)

    def shown_codes(self, codes):
        """A story version with the same name counts as the same hero."""
        latest = {name: code for code, name in self.heroes()}
        return list(dict.fromkeys(latest[self.names[c]] for c in codes if c in self.names))

    def context_choices(self, key):
        """Returns [(value stored in settings, label)]; the first is None (not chosen, or no rule when rule_blocked)."""
        if key == 'rule':
            rules = self.adviser.rules if self.adviser else []
            return [(None, t('rule_none' if self.rule_blocked() else 'rank_any'))] + [(r, rule_text(r)) for r in rules]
        return [(None, t('rank_any'))] + [(g, t('grade_' + g)) for g in advisor.GRADES]

    def rule_blocked(self):
        """A chosen rank below Champion means the match has no Warfare rule."""
        return any(self.cfg[k] and self.cfg[k] not in WARFARE_GRADES for k in ('my_grade', 'opp_grade'))

    def rule_now(self):
        return None if self.rule_blocked() else self.cfg['rule']

    def show_context(self):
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
        self.ended_context.pop(key, None)
        box.selection_clear()
        if key == 'opp_grade':
            self.grade_chosen = self.cfg[key] is not None or self.in_match or self.ended is not None
        self.use_context()
        if key == 'rule' and self.live is not None and self.recorder():
            self.locked(lambda: self.recorder().doubts.rule_chosen(self.rule_now()))
        self.render()

    def use_context(self):
        self.save_cfg()
        if self.adviser:
            self.adviser.set_context(self.cfg['my_grade'], self.cfg['opp_grade'], self.rule_now())
        self.show_context()
        self.shown = None

    def forget_opponent(self):
        self.ended_chosen, self.grade_chosen = self.grade_chosen, False
        self.cfg.update(dict.fromkeys(MATCH_KEYS))
        self.use_context()

    def take(self, heroes, hero):
        turn = advisor.next_turn(self.board_draft)
        if heroes and self.live is None and turn and self.kind in ('pick', 'opp_pick'):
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

    def why_suggested(self, hero):
        row = next((r for r in self.view['rows'] if r['hero'] == hero), None)
        return advisor.reason_text(self.adviser, row) if row and row.get('reasons') else ''

    def poll(self):
        if not self.active and not self.in_match and self.watcher is not None:
            self.stop_watcher()
            self.status = ('idle', None)
        if self.restart_pending and self.watcher is not None and not self.watcher.is_alive():
            self.start_watcher()
        try:
            while True:
                kind, data = self.msgs.get_nowait()
                if kind == 'watch_status':
                    watcher, code, value = data
                    if watcher is not self.watcher or watcher.stopping.is_set():
                        continue
                    kind, data = 'status', (code, value)
                if kind == 'status':
                    self.status = data
                    self.note('game window: ' + self.status_line())
                else:
                    {'update': self.show_progress, 'updated': self.update_finished, 'art': self.art_finished,
                     'record': self.record_loaded, 'facts': self.facts_loaded, 'speed': self.h2h_loaded,
                     'doubts': self.draft_kept, 'shots': self.shots_ready}[kind](*data)
        except queue.Empty:
            pass
        self.follow_draft()
        self.follow_lobby()
        self.turn_page()
        self.render()
        self.follow_offer()
        self.alert()
        self.poll_job = self.root.after(150, self.poll)

    def now(self):
        """Current time on the followed match's time base (Recorder.clock)."""
        rec = self.watcher and self.watcher.rec
        return rec.clock() if rec else time.monotonic()

    def alert(self):
        """Alerts once per turn. The final-ban border waits until the ban suggestions are shown.
        The bell button mutes only the sound."""
        d = self.live

        def look():
            left = time_left(d, self.now())
            return d.turn, left, time_low(d, left)
        turn, left, low = self.locked(look) if d is not None else (None, None, False)
        self.show_time(left, low)
        if turn is None:
            return
        if turn.stage in CALLS and not turn.called and not self.maybe_called(turn):
            turn.called = True
            if self.cfg['sound']:
                self.chime(CALLS[turn.stage][0])
            self.flash()
        if turn.called and not turn.lit and (turn.stage != 'ban' or self.kind == 'ban'):
            turn.lit = True
            self.glow.flash(CALLS[turn.stage][1])
        if low and not turn.warned:
            turn.warned = True
            if self.cfg['sound']:
                self.chime(LOW_SOUND)

    def maybe_called(self, turn):
        """True if the interrupted match got this kind of alert under SAME_TURN seconds ago and it is not yet known
        whether this is the same match (settle_match): hold the alert."""
        old = self.ended and self.ended.turn
        return bool(old and old.stage == turn.stage and old.called and self.now() - self.ended.last < SAME_TURN)

    def flash(self):
        user32 = ctypes.windll.user32
        window = user32.GetAncestor(self.root.winfo_id(), 2)
        if user32.GetAncestor(user32.GetForegroundWindow(), 3) != window:
            flash_taskbar(window, count=FLASHES)

    def render(self):
        live = self.live
        if not self.video:
            for button in self.source_buttons:
                button.state(['disabled' if live is not None else '!disabled'])
        if live is not None:
            self.board_draft = live
        d = self.board_draft

        def look():
            turn = advisor.next_turn(d)
            v = advisor.view(self.adviser, d) if self.adviser else {
                'kind': 'wait', 'title': t('no_data_title'), 'rows': [], 'lead': '', 'note': t('no_data_note')}
            if self.adviser and not self.cfg['auto_update'] and self.model_time is not None:
                age = datetime.datetime.now() - self.model_time
                if age > datetime.timedelta(days=STALE_DAYS):
                    stale = t('note_stale_data', days=age.days)
                    v = {**v, 'note': f"{v['note']} {stale}" if v.get('note') else stale}
            if self.page == 'last' and self.ticked:
                ticked = t('auto_ticked', names=', '.join(self.names.get(c, c) for c in self.ticked))
                v = {**v, 'note': f"{ticked} {v['note']}".rstrip()}
            win = advisor.win_chance(self.adviser, d) if self.adviser else None
            first = {h: self.adviser.first_rate(h) for h in d.picks['opp'] if h} if self.adviser else {}
            missing = advisor.unread(d)
            state = (d.stage, d.first_pick, d.prebans, {s: list(d.picks[s]) for s in SIDES}, {s: list(d.held[s]) for s in SIDES},
                     dict(d.banned), turn, v, self.status, live is None, win, first, missing)
            return state, turn, v, win, first, missing
        state, turn, v, win, first, missing = self.locked(look)
        if state == self.shown:
            return
        self.shown = state
        c = self.palette()
        code = self.status[0]
        color, text = (STAGES[d.stage], t('stage_' + d.stage)) if live is not None and d.stage else (STATUS[code], t('status_' + code))
        if d.upcoming:
            color, text = 'accent', t('stage_preban')
        self.pill.configure(text='● ' + text, style=f'{color}.Pill.TLabel')
        if self.hub:
            self.hub.report(status=[color, text])
        detail = (t('click_to_correct') if live is not None
                  else '' if self.status[0] in ('no_game', 'hidden', 'idle')
                  else status_text(*self.status))
        self.detail.configure(text=detail)
        self.first_btn.configure(text=t('first_' + (d.first_pick or 'none')))
        self.clear_btn.state(['disabled' if live is not None or d.upcoming else '!disabled'])
        if self.compact:
            self.locked(lambda: self.strip.render(d, c, win, missing))
        else:
            self.locked(lambda: self.board.render(d, c, turn and turn[:2], win, first))
        self.advice_title.configure(text=v['title'], style=TITLE_STYLES.get(v['kind'], 'Section.TLabel'))
        self.kind, self.view = v['kind'], v
        if live is not None or d.upcoming:
            self.trace(lambda: self.advice_line(d, v, missing))
        self.advice.render(v, c, self.compact)
        self.show_pairs(bool(v.get('pairs')))
        self.pairs.render(v, c)
        if (live is not None and d.stage in ('my_turn', 'opp_turn') and d.last - d.start >= 3.0
                and any(h is None for s in SIDES for h in d.prebans[s])
                and self.art_checked_draft is not d and not self.art_busy and not self.updater):
            self.art_checked_draft = d
            self.start_art_update()
        if (live is not None and self.video is None and self.cfg['source'] != 'iphone' and self.adviser is not None
                and v.get('kind') != 'wait' and v.get('rows')
                and (d.stage is not None or any(d.prebans) or any(d.picks['me']) or any(d.picks['opp']))):
            self.count_use(self.cfg['source'])
            if self.hub:
                self.hub.report(used=True)

    def advice_line(self, d, v, missing):
        heroes = [row['hero'] for row in v['rows'][:3]]
        if (d, v['kind'], heroes) == self.advised:
            return None
        self.advised = d, v['kind'], heroes
        line = f"advice {v['kind']}: {', '.join(self.names.get(hero, hero) for hero in heroes) or 'none'}"
        if v['kind'] == 'wait':
            line += (f" first_pick={d.first_pick} model={'yes' if self.adviser else 'no'} "
                     f"unread={','.join(f'{side}.{slot + 1}' for side, slot, _ in missing) or 'none'}")
        return line if d.upcoming else f'{line} | {(self.now() - d.last) * 1000:.0f} ms after the picture'

    def show_pairs(self, needed):
        self.draft_card.pack_configure(expand=not needed)
        if needed:
            self.pairs_card.pack(fill='both', expand=True, pady=(self.skin.px(8), 0))
        else:
            self.pairs_card.pack_forget()

    def warm_icons(self, todo=None):
        """Builds the icons in slices of about 8 ms so the first click also opens at once."""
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

    def show_owned(self):
        n, total = len(self.owned), len(self.hero_grid.heroes)
        self.owned_label.configure(text=t('owned_count', n=n, total=total) if n else t('owned_none'))

    def show_tick_buttons(self):
        for key, button in self.tick_btns.items():
            button.configure(text=t(key + ('_shown' if self.hero_grid.searching else '_all')))

    def show_used(self):
        new = self.unticked(self.used_heroes())
        for widget in (self.used_btn, self.used_label):
            widget.pack_forget()
        if not self.used_heroes():
            return
        self.used_label.configure(text=t('used_empty', n=len(new)) if not self.owned else '' if new else t('used_all'))
        if new:
            self.used_btn.configure(text=t('tick_used', n=len(new)))
            self.used_btn.pack(side='right')
        self.used_label.pack(side='right', padx=(0, self.skin.px(8)))

    def used_heroes(self):
        return [h['hero'] for h in self.summary['heroes']] if self.summary else []

    def tick_used(self):
        new = self.own(self.used_heroes())
        self.used_label.configure(text=t('used_done', n=len(new), total=len(self.owned)))

    def unticked(self, codes):
        return [c for c in self.shown_codes(codes) if c not in self.owned]

    def own(self, codes):
        new = self.unticked(codes)
        self.owned |= set(new)
        for code in new:
            self.hero_grid.refresh(code)
        if new:
            self.owned_changed()
        return new

    def owned_changed(self):
        self.show_owned()
        self.show_used()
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
        for code in self.hero_grid.shown:
            if (code in self.owned) != on:
                self.owned ^= {code}
                self.hero_grid.refresh(code)
        self.owned_changed()

    def show_speed(self):
        mine, *others = [int(var.get()) if var.get() and int(var.get()) > 0 else None for var in self.speed_vars]
        others = [s for s in others if s]
        if mine and others:
            self.speed_result.configure(text=t('speed_chance', pct=percent(first_chance(mine, others))), style='Big.TLabel')
        else:
            self.speed_result.configure(text=t('speed_empty_hint'), style='CardMuted.TLabel')
        self.speed_sure.configure(text=t('speed_sure', speed=sure_first(others)) if others else '')

    def choose_h2h(self, side):
        other = self.h2h['b' if side == 'a' else 'a']

        def choose(code):
            self.h2h[side] = code
            self.start_h2h()
        if self.picker and self.picker.winfo_exists():
            self.picker.destroy()
        self.picker = Picker(self, t('choose_hero'), [(c, n) for c, n in self.heroes() if c != other], choose)

    def start_h2h(self):
        h = self.h2h
        h.update(got=None, error=None, busy=bool(h['a'] and h['b']))
        if h['busy']:
            threading.Thread(target=self.fetch_h2h, args=(h['a'], h['b']), daemon=True).start()
        self.show_h2h()

    def fetch_h2h(self, a, b):
        """Runs on a worker thread."""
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
        if (a, b) != (h['a'], h['b']):
            return
        h.update(busy=False, got=got, error=error, matches=matches, days=days)
        self.show_h2h()

    def show_h2h(self):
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
        elif got['n'] < MIN_PAIR:
            head = t('h2h_few', n=MIN_PAIR)
        else:
            n = got['n']
            head = t('h2h_ahead', a=a, b=b, pct=percent(got['b_ahead'] / n), pct_a=percent(got['a_ahead'] / n), n=number(n))
            x = round((got['ratio'] - 1) * 100) if got['ratio'] else 0
            if x >= 100:
                line = t('h2h_times', a=a, b=b, k=f"{got['ratio']:.1f}")
            else:
                line = t('h2h_same', a=a, b=b) if x == 0 else t('h2h_faster' if x > 0 else 'h2h_slower', a=a, b=b, x=abs(x))
            if got['ties']:
                line = t('h2h_ties', pct=percent(got['ties'] / n)) + '\n' + line
        self.h2h_head.configure(text=head, style='Strong.TLabel' if line else 'Card.TLabel')
        self.h2h_line.configure(text=line)
        if line:
            self.h2h_line.pack(anchor='w', pady=(px(4), 0), after=self.h2h_head)
        else:
            self.h2h_line.pack_forget()
        days = h['days']
        period = {'start': day_text(days[0]), 'end': day_text(days[-1])} if days else {}
        self.h2h_source.configure(text=t('h2h_source_days' if days else 'h2h_source', matches=number(h['matches']), **period)
                                  if h['matches'] else '')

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
            account = saved['no']
        self.record_busy = True
        self.record_btn.state(['disabled'])
        self.record_label.configure(text=t('record_loading'))
        threading.Thread(target=self.fetch_record, args=(account, world), daemon=True).start()

    def fetch_record(self, account, world):
        """Runs on a worker thread."""
        try:
            got, error = record.load(account, world, self.record_db), None
            self.trace('my record: loaded')
        except record.AccountError as e:
            self.trace('my record: account or player list not found')
            got, error = None, str(e)
        except Exception as e:
            log_error(traceback.format_exc())
            self.trace(f'my record: failed {type(e).__name__}')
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
        self.save_cfg()
        self.account_box.delete(0, 'end')
        self.account_box.insert(0, got['name'])
        self.server_box.set(next(k for k, v in record.SERVERS.items() if v == got['world']))
        self.show_record()
        self.load_facts()

    def show_record(self):
        if self.tabs.select() != str(self.tab_record):
            self.record_late = True
            return
        self.record_late = False
        account, c = self.cfg['account'], self.palette()
        s = record.summary(account['no'], account['world'], self.record_db) if account else None
        rate = lambda n, won: t('record_rate', rate=f'{won / n:.0%}', won=number(won), n=number(n)) if n else t('no_matches')
        for key, label in self.record_stats.items():
            label.configure(text=NO_DATA if not s else rate(s['games'], s['won']) if key == 'all' else rate(*s[key]),
                            foreground=c['muted'] if not s else '')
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

    def show_data(self):
        if self.adviser:
            m = self.adviser.m
            learned = self.model_time or datetime.datetime.fromtimestamp(os.path.getmtime(advisor.MODEL))
            self.data_label.configure(text=t('data_summary', matches=f"{int(m['matches']):,}", start=day_text(m['days'][0]),
                                             end=day_text(m['days'][1]), when=f'{day_text(learned.date())}, {learned:%H:%M}'))
        else:
            self.data_label.configure(text=t('data_none'))

    def show_players(self):
        self.players_box.configure(values=[t('players', n=number(n), minutes=m) for n, m in PLAYERS.items()])
        self.players_box.current(list(PLAYERS).index(self.cfg['players']))

    def players_chosen(self, _=None):
        self.cfg['players'] = list(PLAYERS)[self.players_box.current()]
        self.save_cfg()
        self.players_box.selection_clear()

    def toggle_auto(self):
        self.cfg['auto_update'] = self.auto_var.get()
        self.save_cfg()
        slide_switch(self.auto_switch, self.cfg['auto_update'])
        if self.updater and self.updater.auto and not self.cfg['auto_update']:
            self.toggle_update()
        self.render()

    def toggle_ask(self):
        self.cfg['ask_pictures'] = self.ask_var.get()
        self.save_cfg()
        slide_switch(self.ask_switch, self.cfg['ask_pictures'])
        if self.watcher:
            self.watcher.ask_pictures = self.cfg['ask_pictures'] and not self.video and self.watcher.source != 'iphone'
            if self.watcher.rec:
                self.watcher.rec.doubts.enabled = self.watcher.ask_pictures
        if not self.cfg['ask_pictures']:
            self.hide_offer()

    def never_ask(self):
        self.ask_var.set(False)
        self.toggle_ask()

    def draft_kept(self, folder, count, last):
        """folder, count: match folder and number of new pictures that may be offered; last: the match's last read."""
        self.offer_at = last + OFFER_AFTER

    def nothing_running(self):
        """True only when it is seen that no match is drafting or about to; seeing nothing (loading, error,
        minimised game) does not count."""
        rec = self.recorder()
        if self.in_match:
            return False
        return self.status[0] == 'no_game' or bool(self.status[0] == 'ok' and rec and rec.quiet_reads >= QUIET_READS
                                                   and time.monotonic() - rec.read_at <= QUIET_FRESH)

    def follow_offer(self):
        """Offers once per match, OFFER_AFTER seconds after its last read; hides at the first screen of another match.
        No sound, flash, tab change or keyboard grab."""
        rec = self.recorder()
        if self.live is not None:
            self.offer_at = None
        if self.offer:
            if self.in_match or (rec and rec.board_seen):
                self.hide_offer()
            return
        if (self.offer_at is None or time.monotonic() < self.offer_at or not self.cfg['ask_pictures'] or self.video or self.compact
                or not self.nothing_running() or not report.feedback_url() or report.window('draft-helper')):
            return
        self.offer_at, self.offer_message = None, ''
        pictures = doubts.waiting(self.drafts)
        if any(picture.state == 'new' for picture in pictures):
            doubts.set_state(pictures, 'offered')
            self.offer = pictures
            self.show_offer()

    def show_offer(self):
        if not self.offer or self.compact:
            self.offer_card.pack_forget()
            return
        px, n, message = self.skin.px, len(self.offer), self.offer_message
        self.offer_label.configure(text=report.text(message, i18n.get_language()) if message else
                                   t('ask_picture_one') if n == 1 else t('ask_pictures', n=n))
        self.offer_view.state(['disabled' if message else '!disabled'])
        self.offer_label.configure(wraplength=self.advice_card.winfo_reqwidth() - 2 * px(OFFER_PAD[0]) - 2 * px(BTN_GAP)
                                   - self.offer_view.winfo_reqwidth() - self.offer_never.winfo_reqwidth())
        if not self.offer_card.winfo_manager():
            self.offer_card.pack(side='bottom', fill='x', padx=(px(8), 0), pady=(px(8), 0), before=self.advice_card)

    def hide_offer(self):
        self.offer = []
        self.show_offer()

    def recount_offer(self):
        if self.offer:
            self.offer = doubts.waiting(self.drafts)
            doubts.set_state(self.offer, 'offered')
            self.show_offer()

    def picture_masker(self):
        rec = self.recorder()
        return rec.doubts.masker if rec else mask.Masker(vision.DraftVision(), screens.ScreenReader())

    def view_pictures(self):
        if self.lift_report():
            return
        self.offer_message = 'shots_preparing'
        self.show_offer()
        threading.Thread(target=self.prepare_offer, daemon=True).start()

    @staticmethod
    def lift_report():
        win = report.window('draft-helper')
        if win is not None:
            win.deiconify()
            win.lift()
            win.focus_force()
        return win is not None

    def prepare_offer(self):
        """Runs on a worker thread."""
        try:
            pictures = doubts.waiting(self.drafts)
            shots = self.shots_of(pictures)
            sent = {shot.id[:2] for shot in shots}
            doubts.set_state([picture for picture in pictures if picture[:2] not in sent], 'hidden')
        except Exception:
            log_error(traceback.format_exc())
            shots = None
        self.post('shots', (shots,))

    def shots_ready(self, shots):
        if not self.offer:
            return
        self.offer_message = ''
        if not shots:
            self.offer_message = 'shots_failed' if shots is None else 'shots_empty'
            self.show_offer()
            self.root.after(OFFER_ERROR_MS, self.hide_offer)
        elif self.lift_report():
            self.recount_offer()
        else:
            self.hide_offer()
            report.open_report(self.root, 'bug', self.report_ctx, self.skin.colors, i18n.get_language(), shots=shots)

    def shots_of(self, pictures, limit=doubts.MAX_PER_OFFER):
        """id: (folder, file, match number in the zip). The match time never goes into the zip."""
        masker, shots, numbers = self.picture_masker(), [], {}
        for picture in pictures:
            data = doubts.sendable(masker, picture)
            if data is None:
                continue
            no = numbers.setdefault(picture.folder, len(numbers) + 1)
            shots.append(report.Shot((picture.folder, picture.file, no), self.picture_label(picture), f'drafts/{no}/{picture.file}', data,
                                     run_records.as_png))
            if len(shots) == limit:
                break
        return shots

    def recorded_shots(self):
        """Called by report on a worker thread: the newest pictures, names masked."""
        return self.shots_of(doubts.recorded(self.drafts))

    @staticmethod
    def shots_extra(ids):
        folders = {}
        for folder, file, no in ids:
            folders.setdefault((folder, no), set()).add(file)
        return [(f'drafts/{no}/{name}', text) for (folder, no), files in folders.items() for name, text in doubts.zip_texts(folder, files)]

    def shots_done(self, sent, removed):
        doubts.set_state(sent, 'sent')
        doubts.set_state(removed, 'removed')
        self.recount_offer()

    @staticmethod
    def picture_label(picture):
        if not picture.marks:
            taken = datetime.datetime.strptime(os.path.basename(picture.folder)[:15], '%Y%m%d_%H%M%S')
            return t('shot_recorded', day=day_text(taken.date()), time=f'{taken:%H:%M}', n=int(picture.file.partition('_')[0]))
        mark = picture.marks[0]
        kind, *where = mark['cell'].split('.')
        if kind == 'rank':
            why = t('why_rank')
        elif kind == 'rule':
            why = t('why_rule', rule=rule_text(mark.get('set') or ''))
        else:
            if kind == 'pick':
                no = doubts.pick_no(picture.folder, where[0], int(where[1]))
                cell = t('pick_' + where[0], no=no) if no else t('card_' + where[0], n=int(where[1]) + 1)
            elif kind == 'preban':
                cell = t('preban_' + where[0], n=int(where[1]) + 1)
            else:
                cell = t('cell_first' if kind == 'first_pick' else 'cell_banned_' + where[0])
            why = t(WHY_TEXT.get(mark['why'], 'why_' + mark['why']), cell=cell)
        more = len(picture.marks) - 1
        return t('why_more', why=why, n=more) if more else why

    def auto_check(self):
        """New hero art is checked daily even with auto update off (light, ~2 s), so new heroes are still recognised
        in picks and pre-bans."""
        self.auto_job = self.root.after(AUTO_NEXT, self.auto_check)
        if self.updater or self.in_match:
            return
        state, now = load_update(self.update_state), datetime.datetime.now()
        if self.cfg['auto_update'] and not self.auto_off and update_due(state, now):
            self.start_update(auto=True)
        elif not self.art_busy and art_due(state, now):
            self.start_art_update()

    def start_art_update(self):
        self.art_busy = True
        threading.Thread(target=self._run_art_update, daemon=True).start()

    def _run_art_update(self):
        try:
            new = art.update(log=lambda text: None)
        except Exception as e:
            self.post('art', (None, f'{type(e).__name__}: {e}'))
            return
        self.post('art', (new, None))

    def art_finished(self, new, error):
        self.art_busy = False
        if error is not None:
            self.note('art check failed: ' + error)
            self.trace('hero picture check failed: ' + error)
            return
        state = load_update(self.update_state)
        state['art'] = datetime.datetime.now()
        save_update(state, self.update_state)
        self.note(f'art check: {new} new pictures')
        self.trace(f'hero picture check: {new} new pictures')
        if new:
            self.drop_unread()
            self.use_new_art()

    def drop_unread(self):
        d, rec = self.art_checked_draft, self.recorder()
        if d is None:
            return
        if rec:
            self.locked(lambda: rec.doubts.new_art(d))
        elif d.folder:
            doubts.drop_unread(d.folder, self.looks_path)

    def use_new_art(self):
        """Must not cut into a match that is drafting."""
        if self.in_match:
            self.root.after(5000, self.use_new_art)
            return
        self.names.update(art.hero_names())
        self.info.update(art.hero_info())
        if self.adviser:
            self.adviser.names.update(self.names)
        self.pictures.cache = {k: v for k, v in self.pictures.cache.items() if k[0] not in ('icon', 'card')}
        self.hero_grid.set_heroes(self.heroes())
        self.shown = None
        if self.watcher:
            self.start_watcher('new_pictures')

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
        self.updater = Updater(self.post, self.cfg['players'], state['since'], auto, self.trace)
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
        asked = not (self.updater and self.updater.auto)
        self.updater = None
        self.tabs.tab(self.tab_data, text=t('tab_data'))
        self.show_progress(100 if ok else 0, text)
        self.update_view.pack_forget()
        self.data_card.pack_configure(expand=False)
        self.update_btn.configure(text=t('btn_update'), style='Accent.TButton')
        self.update_btn.state(['!disabled'])
        self.players_box.state(['!disabled', 'readonly'])
        if asked and self.cfg['sound'] and (ok or text != t('update_stopped')):
            play_sound(ok)
        if ok:
            now = datetime.datetime.now()
            save_update({'since': None, 'finished': now, 'art': now}, self.update_state)
            self.use_new_data()

    def use_new_data(self):
        """Must not cut into a match that is drafting."""
        if self.in_match:
            self.root.after(5000, self.use_new_data)
            return
        self.names.update(art.hero_names())
        self.info.update(art.hero_info())
        self.items = self.advice.items = art.item_names()
        self.adviser = self.advice.adviser = self.pairs.adviser = self.load_adviser()
        self.load_facts()
        self.hero_grid.set_heroes(self.heroes())
        self.show_context()
        self.shown = None
        self.show_owned()
        self.show_data()
        self.render()
        self.start_h2h()
        self.start_watcher('new_data')

    def open_drafts(self):
        os.makedirs(watch.OUT, exist_ok=True)
        os.startfile(watch.OUT)

    def open_report(self, kind):
        return report.open_report(self.root, kind, self.report_ctx, self.skin.colors, i18n.get_language())

    def note(self, text):
        self.notes.append(f'{datetime.datetime.now():%H:%M:%S} {text}')

    def status_line(self):
        """Returns an English code such as 'ok (1920 x 1080)' or 'no_game'. Never the video name or an error text."""
        code, value = self.status
        return code + (' ({} x {})'.format(*value) if isinstance(value, tuple) else '')

    def report_details(self):
        """English lines. The account is only 'set' or not plus the server, never the name or number."""
        c, account, m = self.cfg, self.cfg['account'], self.adviser and self.adviser.m
        data = 'none'
        if m:
            learned = self.model_time or datetime.datetime.fromtimestamp(os.path.getmtime(advisor.MODEL))
            data = f"{number(int(m['matches']))} matches, {m['days'][0]} to {m['days'][1]}, learned {learned:%Y-%m-%d %H:%M}"
        server = account and next((k for k, v in record.SERVERS.items() if v == account['world']), '?')
        return [('Compact', 'on' if self.compact else 'off'), ('Compact in a draft', 'on' if c['auto_compact'] else 'off'),
                ('Automatic update', 'on' if c['auto_update'] else 'off'),
                ('Match data', data), ('Account', f'set (server: {server})' if account else 'not set'),
                ('Game source', 'Video' if self.video else self.cfg['source']), ('Game window', self.status_line())]

    def report_names(self):
        """Account name and number (saved, and being typed): the bug report masks them as <player>."""
        account, typed = self.cfg['account'] or {}, self.account_box.get().strip()
        found = None
        try:
            found = record.parse_account(typed)[0] if typed else None
        except ValueError:
            pass
        return [str(x) for x in (account.get('name'), account.get('no'), typed, found) if x]

    def report_files(self):
        """report.make_zip calls this on a worker thread: do not touch Tk. Draft pictures never go this way, only
        through recorded_shots and the picture offer line."""
        cfg = {k: v for k, v in dict(self.cfg).items() if v is not None}
        path = os.path.join(tempfile.gettempdir(), 'Arkysuite-draft-helper-settings.txt')
        with open(path, 'w', encoding='utf-8') as f:
            f.write(report.settings_text(cfg, REPORT_SETTINGS) + '\n')
        return run_records.log_files(LOGS, watch.runs_to_report(LOGS)) + [('settings.txt', path)]

    def close(self):
        """Returns False if the user chooses not to close."""
        if self.updater:
            if not self.updater.auto and not (self.hub and self.hub.gone) and not messagebox.askyesno(
                    APP_TITLE, t('close_updating'), parent=self.root):
                return False
            self.updater.stop()
        if self.save_job:
            self.root.after_cancel(self.save_job)
            self.save_owned()
        if self.watcher:
            self.watcher.why = 'closed'
            self.watcher.stopping.set()
            self.watcher.join(3)
        self.root.after_cancel(self.poll_job)
        for effects in (self.board.motion, self.strip.motion, self.glow.motion):
            effects.cancel()
        for job in (self.auto_job, self.warm_job):
            if job:
                self.root.after_cancel(job)
        self.cfg['pos'] = [self.root.winfo_x(), self.root.winfo_y()]
        if self.followed is not None:
            self.cfg.update(dict.fromkeys(MATCH_KEYS))
        elif self.lobby_seen is not None:
            self.cfg.update(self.context_before)
        self.save_cfg()
        self.offer = []
        self.root.destroy()


@error_reports.captured_after('draft-helper')
def report_error(exc, val, tb, app=None):
    """pythonw has no console, so errors go to a file. The first error of a run offers a bug report; later ones, or
    while a draft is being read in game, or before the window exists, show the plain error box."""
    log_error(''.join(traceback.format_exception(exc, val, tb)), val)
    try:
        asked = app is not None and report.ask_after_error(app.root, app.report_ctx, app.skin.colors, i18n.get_language(),
                                                           ''.join(traceback.format_exception_only(exc, val)).strip())
    except Exception:
        log_error(traceback.format_exc(), val)
        asked = False
    if not asked:
        messagebox.showerror(APP_TITLE, t('error_details', error=repr(val)))


def first_start():
    for name in ('assets/heroes.json', 'assets/items.json', 'data/model.npz', 'data/gear.json', 'data/speed.json'):
        src, dst = os.path.join(HERE, name), os.path.join(art.DATA, *name.split('/'))
        if not os.path.exists(src):
            continue
        if not os.path.exists(dst) or os.path.getmtime(src) > os.path.getmtime(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            if dst == advisor.MODEL:
                save_update({'since': None, 'finished': datetime.datetime.fromtimestamp(os.path.getmtime(src)), 'art': None})
    done = os.path.join(art.ART, 'complete')
    if not os.path.exists(done):
        def show(part):
            EmbeddedRoot._send({'status': ['warn', t('first_start', part=part)]})
        EmbeddedRoot._send({'loading': True})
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
    mutex = single_instance('Local\\E7DraftHelper', APP_TITLE, visible_only=False)
    if not mutex:
        return
    i18n.set_language(os.environ.get('ARKYSUITE_LANGUAGE') or load_settings()['language'] or i18n.detect())
    if art.DATA != HERE:
        first_start()
    root = EmbeddedRoot(*a.embed) if a.embed else tk.Tk()
    root.report_callback_exception = report_error
    window = App(root, a.video, a.speed, os.path.join(LOGS, 'video_drafts') if a.video else watch.OUT)
    root.report_callback_exception = lambda exc, val, tb: report_error(exc, val, tb, window)
    root.mainloop()


if __name__ == '__main__':
    main()
