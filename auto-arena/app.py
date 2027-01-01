"""PC shell for Auto Arena (NPC Challenge and Battle)."""

import csv
import ctypes
from datetime import datetime
import json
import os
from pathlib import Path
from queue import Empty, Queue
import re
import sys
from threading import Event, Thread
from time import monotonic
import tkinter as tk
from tkinter import ttk
import traceback

sys.path.append(str(Path(__file__).resolve().parents[1] / 'shared'))
import numpy_threads

numpy_threads.limit(1)

from arena import (ALL_SLOTS, FILTER_MODES, FLAGS_PER_PURCHASE, GOLD_PER_REFRESH, MAX_FILTER_HEROES,
                   MODES, NPC_SLOT, SKYSTONE_PER_PURCHASE, Options)
from hero_filter import HeroFilter, validate_icons
from i18n import REASONS, translate
from runner import RECENT_EVERY, RECENT_FRAMES, run_arena
from vision import ArenaVision, ROOT

from adb_game import detect_emulators, enable_bluestacks_adb
from base_frame import BASE_H, BASE_W
from bot_base import DiagBuffer
from emu_source import EmulatorSource, device_text
import error_reports
import hero_art
from hero_grid import HeroPickerDialog, HeroPictures, default_translator
from hotkey import Hotkey, HotkeyTaken, MissedKeyWatch, handle_capture_key, hotkey_ok, hotkey_text
from hub_link import EmbeddedRoot, TOOL_SIZE, TapRight, VERSION, single_instance, use_logo
from lang import detect
from numfmt import NO_DATA, compact_number, number
from opt_in import default_dir, load_json, save_json
import message_box as messagebox
import report
from run_log import LogView, RunLog
import history_ui
import run_records
from run_records import start_log
from sources import BlueStacksArena, SteamArena, find_source
from steam_window import check_admin as check_steam_admin
from theme import CORNERS, PALETTES
from ui_style import (ADV_FIELD_W, BTN_GAP, BUTTON_PAD, CARD_GAP, CARD_PAD, COL_GAP, COMBO_PAD, ENTRY_PAD, FIELD_GAP, FONT_BODY,
                      FONT_VALUE, INFO_GAP, INSET, LEFT_COL, LINK_GAP, MARGIN, PANE_PAD, THEME_ICON, TILE_PAD, TITLE_GAP,
                      CollapsibleSection,
                      IconBar, EstimateLabel, Placeholder, Skin, Tip, apply_base_styles, color_dropdown, dark_title_bar, info_button,
                      mix, play_sound, png_data, rounded_rect, show_help, show_value, status_text, stretch,
                      theme_transition, track_keyboard_focus)
import usage_stats


TOOL = 'auto-arena'
TITLE = 'Auto Arena'
FONT = 'Segoe UI'
DEFAULT_HOTKEY = 'f11'
LANGUAGES = {'en': 'English', 'vi': 'Tiếng Việt'}
SOURCES = {'steam': 'steam', 'emulator': 'emulator'}
IDLE_NPC = 'Open NPC Challenge in the game, then press Start.'
IDLE_BATTLE = 'Open Opponents in the game, then press Start.'
FIGHTING = 'Fighting in Arena…'
WAITING = 'No opponent to fight. Waiting for the free refresh…'
HINT = 'Press Start; run actions will appear here.'
MODE_HELP = ('NPC: runs the NPC Challenge tab and always fights slot 3.\n'
             'Players: runs the Opponents tab, picks randomly among eligible opponent slots, skips lost opponents, resets after a win, and uses Free refresh, or Gold if Refresh with Gold is on.\n'
             'Opponent slots: choose which of the 3 opponent slots (1 to 3, top to bottom) to fight in Players mode (fixed to 3 in NPC mode).')
OPTIONS_HELP = ('Quick Battle: uses available Quick Match chances, then plays normal battles until the battle limit.\n'
                'Buy flags: off by default. Each 5 flags cost 100 Friendship Points while the game offers it (once a day), then 30 Skystone. Max flags counts both and rounds down to a multiple of 5. A blank limit can spend all your Skystone.\n'
                'Refresh with Gold: Players mode only, off by default. Gold only, never Skystone. The price rises with each refresh in a row and returns to 5,000 Gold after a battle. A blank limit can spend all your Gold.')
FILTER_HELP = ('Players mode only. Pick up to 4 heroes. Pick: fight only opponents whose defense has at least N of them. '
               'Avoid: skip opponents with N or more of them. With no hero selected the filter is off. When no opponent '
               'qualifies, the tool refreshes for free, or with Gold if Refresh with Gold is on, or waits for the cooldown.')
SUMMARY = 'Battles: {battles}  Wins: {wins}  Losses: {losses}  Purchases: {purchases}'
SUMMARY_BATTLE = 'Battles: {battles}  Wins: {wins}  Losses: {losses}  Purchases: {purchases}  Refreshes: {free} free / {gold} Gold ({spent} Gold)'
HISTORY_TOTALS = 'Total: {runs} runs · {battles} battles · {wins} wins · {losses} losses'
LOG_COLORS = {'time': 'muted', 'info': 'fg', 'win': 'ok', 'warn': 'warn', 'error': 'bad', 'done': 'ok'}
PILL_STYLE = {'idle': 'muted', 'running': 'ok', 'done': 'ok', 'stopped': 'warn', 'failed': 'bad'}
PILL_TEXT = {'idle': 'Ready', 'running': 'Running', 'done': 'Done', 'stopped': 'Stopped', 'failed': 'Error'}
RESULT_TEXT = {'done': 'Finished', 'stopped': 'Stopped', 'failed': 'Error'}
HISTORY_COLUMNS = [('started', 'Started', 132), ('minutes', 'Min', 52), ('battles', 'Battles', 64),
                   ('wins', 'Wins', 56), ('losses', 'Losses', 56), ('result', 'Result', 76)]
HISTORY_FIELDS = ['started', 'minutes', 'battles', 'wins', 'losses', 'purchases', 'refreshes',
                  'free_refreshes', 'gold_refreshes', 'gold_spent', 'mode', 'outcome', 'code', 'result']
DIAG_KEEP_RUNS = 5
STOPPED_FRAMES = 3
# Where a checkbox's text starts, for a line under it.
CHECK_TEXT_X = 24
END_RE = re.compile(r'end:\s*(.+)$')
KV_RE = re.compile(r'([a-z_]+)=([^\s]+)')
MODE_RE = re.compile(r'\bmode=(npc|battle)\b')
_APP = None


def duration(seconds):
    seconds = int(max(0, seconds))
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f'{h}:{m:02d}:{s:02d}' if h else f'{m}:{s:02d}'


def parse_end_record(file):
    try:
        with open(file, 'rb') as handle:
            head = handle.readline(4000).decode('utf-8', 'replace')
            size = file.stat().st_size
            handle.seek(max(0, size - 8000))
            tail = handle.read().decode('utf-8', 'replace')
    except OSError:
        return None
    matches = END_RE.findall(tail)
    if not matches:
        return None
    fields = dict(KV_RE.findall(matches[-1]))
    code = fields.get('code', '')
    if not code or code == '-':
        return None
    try:
        after = float(fields.get('after', '0').rstrip('s'))
    except ValueError:
        after = 0.0

    def as_int(name):
        try:
            return int(fields.get(name, '0'))
        except ValueError:
            return 0

    mode_match = MODE_RE.search(head)
    return {
        'result': fields.get('result', 'failed'),
        'code': code,
        'after': after,
        'battles': as_int('battles'),
        'wins': as_int('wins'),
        'losses': as_int('losses'),
        'purchases': as_int('purchases'),
        'refreshes': as_int('refreshes'),
        'free_refreshes': as_int('free_refreshes'),
        'gold_refreshes': as_int('gold_refreshes'),
        'gold_spent': as_int('gold_spent'),
        'mode': mode_match.group(1) if mode_match else '',
    }


class SessionLog(RunLog):
    def __init__(self, file, queue):
        self.logfile = file
        self.on_log = lambda line, level: queue.put(('log', (line, level)))


class SteppedSlider(tk.Canvas):
    """Anti-aliased discrete integer slider with pill track, accent fill, step ticks, and ring thumb."""

    def __init__(self, parent, skin, from_=1, to=2, value=1, command=None):
        px = skin.px
        self._skin = skin
        self._from = int(from_)
        self._to = max(int(from_) + 1, int(to))
        self._value = max(self._from, min(self._to, int(value)))
        self._state = 'normal'
        self._command = command
        self._colors = PALETTES['light']
        self._hover = False
        self._dragging = False
        self._images = {}
        super().__init__(parent, height=px(34), highlightthickness=0, bd=0, takefocus=True)
        self.bind('<Configure>', lambda _e: self._draw())
        self.bind('<Button-1>', self._on_press)
        self.bind('<B1-Motion>', self._on_drag)
        self.bind('<ButtonRelease-1>', self._on_release)
        self.bind('<Motion>', self._on_motion)
        self.bind('<Leave>', self._on_leave)
        self.bind('<Left>', lambda _e: self._nudge(-1))
        self.bind('<Right>', lambda _e: self._nudge(1))

    def _keep(self, key, make):
        img = self._images.get(key)
        if img is None:
            img = tk.PhotoImage(master=self, data=png_data(make()))
            self._images[key] = img
        return img

    def set(self, value):
        v = max(self._from, min(self._to, int(round(float(value)))))
        if v != self._value:
            self._value = v
            self._draw()

    def set_range(self, from_, to):
        self._from = int(from_)
        self._to = max(self._from + 1, int(to))
        self._value = max(self._from, min(self._to, self._value))
        self._draw()

    def set_state(self, state):
        if state != self._state:
            self._state = state
            self.configure(cursor='hand2' if state == 'normal' else '')
            self._draw()

    def set_colors(self, colors):
        self._colors = colors
        self._images.clear()
        self._draw()

    def configure(self, cnf=None, **kw):
        redraw = False
        if 'state' in kw:
            self._state = str(kw.pop('state'))
            redraw = True
        if 'from_' in kw:
            self._from = int(kw.pop('from_'))
            redraw = True
        if 'to' in kw:
            self._to = max(self._from + 1, int(kw.pop('to')))
            redraw = True
        if cnf or kw:
            super().configure(cnf or {}, **kw)
        if redraw:
            self._value = max(self._from, min(self._to, self._value))
            super().configure(cursor='hand2' if self._state == 'normal' else '')
            self._draw()

    config = configure

    def cget(self, key):
        if key == 'state':
            return self._state
        return super().cget(key)

    def _geometry(self):
        px = self._skin.px
        w = max(px(80), self.winfo_width() or self.winfo_reqwidth())
        h = max(px(30), self.winfo_height() or self.winfo_reqheight())
        pad_x = px(12)
        cy = px(13)
        return w, h, pad_x, w - pad_x, cy

    def _step_x(self, val, x0, x1):
        span = max(1, self._to - self._from)
        return x0 + (x1 - x0) * (val - self._from) / span

    def _val_from_x(self, x):
        _, _, x0, x1, _ = self._geometry()
        if x1 <= x0:
            return self._from
        frac = max(0.0, min(1.0, (x - x0) / (x1 - x0)))
        return int(round(self._from + frac * (self._to - self._from)))

    def _emit(self, val):
        val = max(self._from, min(self._to, val))
        if val != self._value:
            self._value = val
            self._draw()
            if self._command:
                self._command(val)

    def _on_press(self, event):
        if self._state != 'normal':
            return
        self.focus_set()
        self._dragging = True
        self._emit(self._val_from_x(event.x))
        self._draw()

    def _on_drag(self, event):
        if self._state != 'normal' or not self._dragging:
            return
        self._emit(self._val_from_x(event.x))

    def _on_release(self, _event):
        if self._dragging:
            self._dragging = False
            self._draw()

    def _on_motion(self, _event):
        if self._state == 'normal' and not self._hover:
            self._hover = True
            self._draw()

    def _on_leave(self, _event):
        if self._hover:
            self._hover = False
            self._draw()

    def _nudge(self, delta):
        if self._state == 'normal':
            self._emit(self._value + delta)

    def _draw(self):
        c = self._colors
        px = self._skin.px
        w, h, x0, x1, cy = self._geometry()
        self.delete('all')
        super().configure(bg=c['card'])
        disabled = self._state != 'normal'
        track_h = max(4, px(6))
        track_w = max(8, int(round(x1 - x0)))
        track_r = track_h / 2
        track_fill = mix(c['card'], c['border'], 0.35 if disabled else 0.55)
        track_img = self._keep(('track', track_w, track_h, track_fill),
                               lambda: rounded_rect(track_w, track_h, track_r, track_fill))
        self.create_image(x0, cy, anchor='w', image=track_img)

        thumb_x = x0 if disabled else self._step_x(self._value, x0, x1)
        active_w = int(round(thumb_x - x0))
        if not disabled and active_w >= track_h:
            accent = c['accent']
            fill_img = self._keep(('fill', active_w, track_h, accent),
                                  lambda: rounded_rect(active_w, track_h, track_r, accent))
            self.create_image(x0, cy, anchor='w', image=fill_img)

        dot_d = max(5, px(6))
        font_norm = self._skin.font(FONT_BODY)
        font_bold = self._skin.font(FONT_BODY + ('bold',))
        for val in range(self._from, self._to + 1):
            vx = self._step_x(val, x0, x1)
            active = not disabled and val <= self._value
            dot_col = c['disabled'] if disabled else (c['accent'] if active else mix(c['card'], c['muted'], 0.7))
            dot_img = self._keep(('dot', dot_d, dot_col),
                                 lambda d=dot_d, col=dot_col: rounded_rect(d, d, d / 2, col))
            self.create_image(vx, cy, image=dot_img)
            lbl_col = c['disabled'] if disabled else (c['fg'] if val == self._value else c['muted'])
            self.create_text(vx, cy + px(14), text=str(val), fill=lbl_col,
                             font=font_bold if (not disabled and val == self._value) else font_norm,
                             anchor='center')

        td = px(18 if (self._hover or self._dragging) and not disabled else 16)
        ring = c['disabled'] if disabled else c['accent']
        inner = mix(c['card'], c['bg'], 0.35) if disabled else (mix(c['card'], c['accent'], 0.14) if self._hover else c['card'])
        thumb_img = self._keep(('thumb', td, inner, ring),
                               lambda d=td, f=inner, b=ring: rounded_rect(d, d, d / 2, f, b, max(2.0, px(2.5))))
        self.create_image(thumb_x, cy, image=thumb_img)


class App:
    def __init__(self, root):
        global _APP
        _APP = self
        self.root = root
        self.hub = root if isinstance(root, EmbeddedRoot) else None
        self.events = Queue()
        self.stop = Event()
        self.worker = None
        self.closing = False
        self.state = 'idle'
        self.run_started = None
        self._copied_job = None
        self._showing_hint = False
        self.hotkey_handle = None
        self.missed_key_watch = None
        self.capturing_hotkey = False
        self.history_reasons = {}
        self.totals = {'battles': None, 'wins': None, 'losses': None}
        self.elapsed = None
        self.data = Path(default_dir()) / TOOL
        self.logs = self.data / 'logs'
        self.diag_dir = self.logs / 'diag'
        self.history_path = self.logs / 'history.csv'
        self.legacy_hidden_path = self.data / 'history_hidden.json'
        self.settings = self.data / 'settings.json'
        saved = load_json(self.settings)
        if not isinstance(saved, dict):
            saved = {}
        saved_lang = saved.get('language')
        self.language = (self.hub.language if self.hub and self.hub.language in LANGUAGES else
                         saved_lang if saved_lang in LANGUAGES else detect())
        if self.language not in LANGUAGES:
            self.language = 'en'
        saved_theme = saved.get('theme')
        self.theme = (self.hub.theme if self.hub and self.hub.theme in PALETTES else
                      saved_theme if saved_theme in PALETTES else 'light')
        self.sound = (bool(self.hub.sound) if self.hub and self.hub.sound is not None else
                      saved.get('sound') is not False)
        if self.hub:
            self.hub.on_theme = self.set_theme
            self.hub.on_language = self.set_language
            self.hub.on_sound = lambda value: self.set_sound(value, from_hub=True)

        self.labels = []
        self._texts = []
        self._slot_images = {}
        self._slot_drawn = {}
        self._lockable = []
        self._hints = []
        self.help_entries = []
        self.steam_window = SteamArena()
        self.report_ctx = {
            'tool': TITLE,
            'key': TOOL,
            'version': VERSION,
            'data': str(self.data),
            'run_details': self.report_run,
            'details': self.report_details,
            'log_tail': lambda: self.emu.hide_devices(self.log_view.text()),
            'make_file': self.report_files,
            'game_pictures': self.report_pictures,
            'list_runs': self.report_run_choices,
            'for_run': self.report_ctx_for_run,
            'theme': lambda: self.theme,
            'busy': lambda: self.worker is not None,
            'latest': report.latest_known,
        }

        self.style = ttk.Style(root)
        self.style.theme_use('clam')
        self.skin = Skin(root, self.style)
        messagebox.setup(root, lambda: (self.skin.colors, self.language))
        px = self.skin.px
        self.skin.apply(PALETTES[self.theme])
        root.title(TITLE)
        root.resizable(False, False)
        win_w, win_h = px(TOOL_SIZE[0]), px(TOOL_SIZE[1])
        root.geometry(f'{win_w}x{win_h}')
        root.minsize(win_w, win_h)
        root.protocol('WM_DELETE_WINDOW', self.close)
        track_keyboard_focus(root)

        saved_source = saved.get('source')
        saved_source = {'Steam': 'steam', 'BlueStacks': 'emulator'}.get(saved_source, saved_source)
        saved_mode = saved.get('mode')
        saved_slots = saved.get('slots')
        if not (isinstance(saved_slots, list) and all(isinstance(i, int) and i in ALL_SLOTS for i in saved_slots)):
            saved_slots = list(ALL_SLOTS)
        self.mode = tk.StringVar(value=saved_mode if saved_mode in MODES else 'npc')
        self._syncing_slots = False
        self.player_slots = list(saved_slots)
        self.slot_vars = [tk.BooleanVar(value=False) for _ in ALL_SLOTS]
        for var in self.slot_vars:
            var.trace_add('write', self.on_slot_var_change)
        self.sync_slot_vars()
        self.battles = tk.StringVar(value=str(saved.get('battles', '10')))
        self.minutes = tk.StringVar(value=str(saved.get('minutes', '30')))
        self.losses = tk.StringVar(value=str(saved.get('losses', '3')))
        # Keep settings and the runner in purchases. Only the input is in flags.
        purchases = str(saved.get('max_purchases', '1'))
        try:
            flags = str(max(0, int(purchases)) * FLAGS_PER_PURCHASE) if purchases else ''
        except ValueError:
            flags = '0'
        self.max_flags = tk.StringVar(value=flags)
        self.quick = tk.BooleanVar(value=saved.get('quick') is True)
        self.buy = tk.BooleanVar(value=saved.get('buy') is True)
        self.buy_refresh_gold = tk.BooleanVar(value=saved.get('buy_refresh_gold') is True)
        self.max_refresh_gold = tk.StringVar(value=str(saved.get('max_refresh_gold', '1')))
        saved_fm = saved.get('filter_mode')
        self.filter_mode = tk.StringVar(value=saved_fm if saved_fm in FILTER_MODES else 'pick')
        raw_fh = saved.get('filter_heroes')
        seen_fh = []
        if isinstance(raw_fh, list):
            for item in raw_fh:
                if isinstance(item, str) and item and item not in seen_fh and len(seen_fh) < MAX_FILTER_HEROES:
                    seen_fh.append(item)
        self.filter_heroes = seen_fh
        try:
            saved_fmin = int(saved.get('filter_min', 1))
        except (TypeError, ValueError):
            saved_fmin = 1
        self.filter_min = tk.IntVar(value=max(1, min(saved_fmin, max(1, len(self.filter_heroes)))))
        self.keep_streak = tk.BooleanVar(value=saved.get('keep_streak') is True)
        self.hero_pictures = HeroPictures(self.root)
        self._hero_info = {}
        self._hero_downloading = False
        self._hero_load_error = False
        self._hero_card_canvases = []
        self._hero_card_tips = []
        self._syncing_slider = False
        saved_hotkey = str(saved.get('stop_hotkey', DEFAULT_HOTKEY)).lower()
        self.stop_hotkey = saved_hotkey if hotkey_ok(saved_hotkey) else DEFAULT_HOTKEY
        saved_adb = saved.get('adb_serial')
        saved_adb = saved_adb.strip() if isinstance(saved_adb, str) else ''
        saved_choice = saved.get('emulator_choice')
        emulator_choice = (tuple(saved_choice) if isinstance(saved_choice, list) and len(saved_choice) == 2
                           and all(isinstance(v, str) for v in saved_choice) else ())
        saved_restore = saved.get('auto_restore') is True
        self.restore_var = tk.BooleanVar(value=saved_restore)
        self.status_message = self.idle_status()

        main = ttk.Frame(root, padding=self.skin.pad(MARGIN))
        main.pack(fill='both', expand=True)

        header = ttk.Frame(main)
        header.pack(fill='x', pady=(0, px(CARD_GAP)))
        self.status_label = ttk.Label(header, text='', style='muted.Pill.TLabel')
        self.status_label.pack(side='left')
        self.bar = IconBar(header, self.skin,
                           {'sound': self.toggle_sound, 'pin': lambda: None, 'size': lambda: None,
                            'theme': self.toggle_theme},
                           dict.fromkeys(IconBar.ORDER, ''), lang=lambda: self.language, report=self.open_report)
        self.bar.frame.pack(side='right')
        for button in self.bar.buttons.values():
            button.configure(takefocus=True)
        lang_row = ttk.Frame(header)
        if not self.hub:
            lang_row.pack(side='right', padx=(0, px(LINK_GAP)))
        self.lang_box = ttk.Combobox(lang_row, state='readonly', width=11, values=list(LANGUAGES.values()),
                                     style='TCombobox')
        self.lang_box.current(list(LANGUAGES).index(self.language))
        self.lang_box.bind('<<ComboboxSelected>>', lambda _event: self.change_language())
        self.lang_box.pack(side='left')

        body = ttk.Frame(main)
        body.pack(fill='both', expand=True)
        left = ttk.Frame(body)
        left.grid(row=0, column=0, sticky='nsew')
        right = ttk.Frame(body)
        right.grid(row=0, column=1, sticky='nsew', padx=(px(COL_GAP), 0))
        body.columnconfigure(0, minsize=px(LEFT_COL))
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        self.emu = EmulatorSource(
            root=self.root, skin=self.skin, steam_window=self.steam_window,
            base=(BASE_W, BASE_H), t=self.t, tr=self._tr, get_lang=lambda: self.language,
            palette=self.palette, is_bot=lambda: self.worker is not None,
            is_pinned=lambda: False, pinned_hwnds=set(),
            pin_game=lambda _on: True, fit_window=self.fit_window,
            log=lambda msg, level='info': self.write_log(msg, level),
            save_settings=lambda: self.persist_settings(),
            on_title=self.show_title, on_steam_status=self.show_steam_status,
            lock_on_search=lambda: (self.start_button,),
            settings_widgets=self._lockable, hints=self._hints,
            saved_source=saved_source, adb_serial=saved_adb,
            emulator_choice=emulator_choice,
            adb_cls=lambda: BlueStacksArena, detect_fn=lambda: detect_emulators(),
            enable_adb_fn=lambda: enable_bluestacks_adb(),
            ask_fn=lambda title, msg: messagebox.askokcancel(title, msg, parent=self.root),
            err_fn=lambda title, msg: messagebox.showerror(title, msg, parent=self.root))
        game, game_header = self.section(left, 'Game')
        self.emu.build_game_card(game, status_header=game_header)
        self.source_var, self.win_label, self.find_btn = self.emu.source_var, self.emu.win_label, self.emu.find_btn
        self.device_box, self.adb_var = self.emu.device_box, self.emu.adb_var
        self.source = self.emu.source_var
        for button in self.emu.source_btns:
            button.configure(style='Arena.Seg.TRadiobutton')
        self.find_btn.configure(style='Arena.Card.TButton')
        self.device_box.configure(style='Arena.Card.TCombobox')

        mode_card, _ = self.section(left, 'Mode', help_text=MODE_HELP)
        track = self.skin.segments(mode_card)
        track.pack(fill='x', pady=(0, px(4)))
        track.columnconfigure((0, 1), weight=1, uniform='mode')
        self.mode_buttons = []
        for col, (value, text) in enumerate((('npc', 'NPC'), ('battle', 'Players'))):
            seg = ttk.Radiobutton(track, text=self.t(text), variable=self.mode, value=value,
                                  style='Arena.Seg.TRadiobutton', command=self.on_mode_change)
            seg.grid(row=0, column=col, sticky='ew')
            self.labels.append((seg, text))
            self.mode_buttons.append(seg)
        slot_row = ttk.Frame(mode_card, style='CardInner.TFrame')
        slot_row.pack(fill='x', pady=(px(4), 0))
        self.slot_label = ttk.Label(slot_row, text=self.t('Opponent slots'), style='Card.TLabel')
        self.slot_label.pack(side='left')
        self.labels.append((self.slot_label, 'Opponent slots'))
        slot_group = ttk.Frame(slot_row, style='CardInner.TFrame')
        slot_group.pack(side='right')
        slot_group.columnconfigure((0, 2, 4), weight=1, uniform='slot')
        slot_group.columnconfigure((1, 3), minsize=px(BTN_GAP))
        self.slot_checks = []
        for idx, var in enumerate(self.slot_vars):
            check = ttk.Checkbutton(slot_group, text=str(idx + 1), variable=var, style='Arena.Slot.TCheckbutton')
            check.grid(row=0, column=idx * 2, sticky='ew')
            self.slot_checks.append(check)

        limits, _ = self.section(left, 'Limits')
        limits.columnconfigure(0, weight=1)
        _, self.battles_entry = self.number_row(limits, 'Max battles', self.battles, 0)
        _, self.minutes_entry = self.number_row(limits, 'Stop after (minutes)', self.minutes, 1)
        self.losses_label, self.losses_entry = self.number_row(limits, 'Stop after losing (battles)', self.losses, 2)
        self.fields = [self.battles_entry, self.minutes_entry]

        options, _ = self.section(left, 'Options', help_text=OPTIONS_HELP)
        for text, value in (('Quick Battle', self.quick), ('Buy flags', self.buy)):
            button = ttk.Checkbutton(options, text=self.t(text), variable=value, style='TCheckbutton',
                                     command=self.update_controls)
            button.pack(anchor='w')
            self.labels.append((button, text))
            self.fields.append(button)
        purchase_row = ttk.Frame(options, style='CardInner.TFrame')
        purchase_row.pack(fill='x', pady=(px(2), 0))
        purchase_row.columnconfigure(0, weight=1)
        self.purchase_label, self.purchase_field = self.number_row(purchase_row, 'Max flags', self.max_flags, 0)
        self.purchase_field.grid_configure(column=2)
        self.flag_cost = EstimateLabel(purchase_row, self.skin, text_style='Card.TLabel')
        self.flag_cost_tip = Tip(self.flag_cost, '', wrap=self.skin.px(220), left=True)
        self.flag_cost.grid(row=0, column=1, sticky='e', padx=(0, px(BTN_GAP)))
        self.skystone_icon = self.skin.item_icon(ROOT.parent / 'secret-shop' / 'assets', 'skystone', 16)
        self.max_flags.trace_add('write', lambda *_: self.update_flag_cost())
        self.purchase_field.bind('<FocusOut>', self.normalize_flags, add='+')
        self.update_flag_cost()
        self.purchase_label.configure(compound='right',
                                      image=self.skin.item_icon(ROOT / 'assets', 'flag', 16, lead=4))
        gold_row = ttk.Frame(options, style='CardInner.TFrame')
        gold_row.pack(fill='x')
        gold_row.columnconfigure(0, weight=1)
        gold_row.rowconfigure(0, weight=1)
        self.gold_row = gold_row
        self.buy_refresh_gold_check = ttk.Checkbutton(gold_row, text=self.t('Refresh with Gold'),
                                                      variable=self.buy_refresh_gold, style='TCheckbutton',
                                                      command=self.update_controls)
        self.buy_refresh_gold_check.grid(row=0, column=0, sticky='w', padx=(0, px(BTN_GAP)))
        self.labels.append((self.buy_refresh_gold_check, 'Refresh with Gold'))
        self.refresh_gold_cost = EstimateLabel(gold_row, self.skin, text_style='Card.TLabel')
        self.refresh_gold_cost_tip = Tip(self.refresh_gold_cost, '', wrap=self.skin.px(220), left=True)
        # Under the checkbox text: between it and the field the words do not fit.
        self.refresh_gold_cost.grid(row=1, column=0, sticky='w', padx=(px(CHECK_TEXT_X), px(BTN_GAP)))
        self.refresh_gold_field = ttk.Entry(
            gold_row, textvariable=self.max_refresh_gold, width=7, justify='right', validate='key',
            style='Arena.TEntry',
            validatecommand=(gold_row.register(lambda val: re.fullmatch(r'\d*', val) is not None), '%P'),
        )
        self.refresh_gold_field.grid(row=0, column=1, rowspan=2, sticky='e')
        self.refresh_gold_label = self.buy_refresh_gold_check
        gold_hint = Placeholder(self.refresh_gold_field, self.max_refresh_gold, self.t('no limit'),
                                off=lambda: self.mode.get() != 'battle' or not self.buy_refresh_gold.get())
        self.labels.append((gold_hint.hint, 'no limit'))
        self._hints.append(gold_hint)
        self.gold_icon = self.skin.item_icon(ROOT.parent / 'secret-shop' / 'assets', 'gold', 16)
        self.max_refresh_gold.trace_add('write', lambda *_: self.update_refresh_gold_cost())
        self.update_refresh_gold_cost()

        self.advanced = CollapsibleSection(left, self.skin, on_toggle=lambda _opened: self.fit_window())
        self.advanced.label.configure(text=self.t('Advanced'))
        self.labels.append((self.advanced.label, 'Advanced'))
        adv = self.advanced.body
        self.steam_adv, self.emu_adv, self.emu_restore = self.emu.build_adv_frames(adv)
        self.emu.adb_entry.configure(style='Arena.TEntry')
        for parent in (self.steam_adv, self.emu_restore):
            check = self._tr(ttk.Checkbutton(parent, variable=self.restore_var, style='TCheckbutton',
                                             command=self.persist_settings), 'auto_restore')
            check.pack(anchor='w')
            self._lockable.append((check, 'normal'))

        self.hk_row = ttk.Frame(adv, style='CardInner.TFrame')
        self.hk_row.pack(fill='x', pady=(px(4), 0))
        self.hk_row.columnconfigure(0, weight=1)
        self.hk_row.columnconfigure(1, minsize=px(ADV_FIELD_W))
        hk_lbl = ttk.Label(self.hk_row, text=self.t('Stop hotkey'), style='Card.TLabel')
        hk_lbl.grid(row=0, column=0, sticky='w', padx=(0, px(BTN_GAP)))
        self.labels.append((hk_lbl, 'Stop hotkey'))
        self.hotkey_btn = ttk.Button(self.hk_row, text=hotkey_text(self.stop_hotkey), width=14,
                                     command=self.capture_hotkey, style='Arena.Card.TButton')
        self.hotkey_btn.grid(row=0, column=1, sticky='ew')
        self.hotkey_btn.bind('<KeyPress>', self.on_hotkey_key)
        self.hotkey_btn.bind('<FocusOut>', lambda _event: self.end_hotkey_capture())
        self._lockable.append((self.hotkey_btn, 'normal'))

        actions = ttk.Frame(left)
        actions.pack(side='bottom', fill='x', pady=(px(4), 0))
        self.start_button = ttk.Button(actions, text=self.t('Start'), command=self.begin, style='Big.Accent.TButton')
        self.start_button.pack(fill='x')
        self.stop_button = ttk.Button(actions, text=self.stop_text(), command=self.stop.set,
                                      style='Big.Danger.TButton')
        self.labels.append((self.start_button, 'Start'))
        self.root.bind('<Escape>', lambda _event: None if self.capturing_hotkey else self.stop.set())

        cards = ttk.Frame(right)
        cards.pack(fill='x')
        self.card_titles = {}
        self.card_values = {}
        for i, (key, title) in enumerate((('battles', 'Battles'), ('wins', 'Wins'),
                                          ('losses', 'Losses'), ('time', 'Time'))):
            card = ttk.Frame(cards, style='Card.TFrame', padding=self.skin.pad(TILE_PAD))
            card.grid(row=0, column=i, sticky='nsew', padx=(0 if i == 0 else px(CARD_GAP), 0))
            cards.columnconfigure(i, weight=1, uniform='card')
            label = ttk.Label(card, text=self.t(title), style='CardTitle.TLabel')
            label.pack(anchor='w')
            self.card_titles[key] = label
            self.labels.append((label, title))
            value = ttk.Label(card)
            show_value(value, NO_DATA)
            value.pack(anchor='w')
            self.card_values[key] = value

        self.progress = ttk.Progressbar(right, mode='determinate', maximum=1.0, style='Run.Horizontal.TProgressbar')
        self.progress.pack(fill='x', pady=(px(CARD_GAP), 0))
        self.status = ttk.Label(right, text=self.t(self.status_message), style='Muted.TLabel',
                                wraplength=300, justify='left')
        right.bind('<Configure>', lambda e: self.status.configure(wraplength=max(200, e.width - px(INSET))))
        self.status.pack(anchor='w', padx=(px(INSET), 0))

        self.right_body = ttk.Frame(right)
        self.right_body.pack(fill='both', expand=True, pady=(px(CARD_GAP), 0))
        self.right_body.columnconfigure(0, weight=1)
        self.right_body.rowconfigure(0, weight=1)
        self.tabs = ttk.Notebook(self.right_body)
        self.tabs.grid(row=0, column=0, sticky='nsew')

        log_tab = self.skin.pane(self.tabs)
        self.tabs.add(log_tab, text=self.t('Log'))
        log_bottom = ttk.Frame(log_tab, style='Log.TFrame', padding=self.skin.pad((INSET - PANE_PAD, 8, INSET - PANE_PAD, 4)))
        log_bottom.pack(side='bottom', fill='x')
        ttk.Frame(log_tab, style='PaneLine.TFrame', height=1).pack(side='bottom', fill='x')
        self.log_copied_label = ttk.Label(log_bottom, text='', style='Log.Muted.TLabel')
        self.log_copied_label.pack(side='left')
        log_actions = ttk.Frame(log_bottom, style='Log.TFrame')
        log_actions.pack(side='right')
        self.clear_log_btn = ttk.Button(log_actions, text=self.t('Clear'), command=self.clear_log,
                                        style='Ghost.Log.TButton')
        self.clear_log_btn.pack(side='left', padx=(0, px(8)))
        self.copy_log_btn = ttk.Button(log_actions, text=self.t('Copy log'), command=self.copy_log,
                                       style='Log.TButton')
        self.copy_log_btn.pack(side='left')
        self.labels.extend(((self.copy_log_btn, 'Copy log'), (self.clear_log_btn, 'Clear')))
        self.log_box = tk.Text(log_tab, height=6, width=48, state='disabled', font=self.skin.font(FONT_BODY),
                               relief='flat', borderwidth=0, highlightthickness=0, wrap='word',
                               padx=px(INSET - PANE_PAD), pady=px(1), spacing1=1)
        log_scroll = ttk.Scrollbar(log_tab, orient='vertical', command=self.log_box.yview)
        self.log_box.configure(yscrollcommand=log_scroll.set)
        log_scroll.pack(side='right', fill='y')
        self.log_box.pack(side='left', fill='both', expand=True)
        self.log_view = LogView(self.log_box, LOG_COLORS)

        hist_tab = self.skin.pane(self.tabs)
        self.tabs.add(hist_tab, text=self.t('History'))
        history_ui.build_footer(self, hist_tab, open_data_cmd=self.open_data_folder)
        self.history_totals = ttk.Label(hist_tab, text='', style='Log.Muted.TLabel',
                                        padding=self.skin.pad((INSET - PANE_PAD, 1, INSET - PANE_PAD, 4)))
        self.history_totals.pack(side='top', fill='x')
        self.history = ttk.Treeview(hist_tab, columns=[col for col, _, _ in HISTORY_COLUMNS], show='headings',
                                    height=5, selectmode='extended')
        for name, _, width in HISTORY_COLUMNS:
            w = px(width)
            self.history.column(name, width=w, minwidth=w,
                                anchor='w' if name in ('started', 'result') else 'e',
                                stretch=name == 'started')
        self.history_scroll = ttk.Scrollbar(hist_tab, orient='vertical', command=self.history.yview)
        self.history.configure(yscrollcommand=self.history_scroll.set)
        self.history_scroll.pack(side='right', fill='y')
        self.history.pack(side='left', fill='both', expand=True, padx=(px(INSET - PANE_PAD), 0))
        history_ui.bind_tree(self)
        self.history_empty = ttk.Label(hist_tab, text=self.t('No runs yet.'), style='Empty.TLabel')
        self.labels.append((self.history_empty, 'No runs yet.'))

        self.filter_card = ttk.Frame(self.right_body, style='Card.TFrame', padding=self.skin.pad(CARD_PAD))
        self.filter_card.grid(row=1, column=0, sticky='nsew', pady=(px(CARD_GAP), 0))
        fhead = ttk.Frame(self.filter_card, style='CardInner.TFrame')
        fhead.pack(fill='x')
        ftitle = ttk.Label(fhead, text=self.t('Opponent filter'), style='Section.TLabel')
        ftitle.pack(side='left')
        self.labels.append((ftitle, 'Opponent filter'))
        finfo = info_button(fhead, self.skin,
                            lambda: show_help(self.root, self.skin.colors, self.t('Opponent filter'),
                                              self.t(FILTER_HELP), self.language),
                            lang=lambda: self.language)
        finfo.pack(side='left', padx=(px(INFO_GAP), 0))
        self.help_entries.append((finfo, 'Opponent filter', FILTER_HELP))
        ftrack = self.skin.segments(fhead)
        ftrack.pack(side='right')
        self.filter_mode_buttons = []
        for col, (value, text) in enumerate((('pick', 'Pick'), ('avoid', 'Avoid'))):
            seg = ttk.Radiobutton(ftrack, text=self.t(text), variable=self.filter_mode, value=value,
                                  style='Arena.Seg.TRadiobutton', command=self.on_filter_mode_change)
            seg.grid(row=0, column=col, sticky='ew')
            self.labels.append((seg, text))
            self.filter_mode_buttons.append(seg)
        hero_row = ttk.Frame(self.filter_card, style='CardInner.TFrame')
        hero_row.pack(fill='x', pady=(px(TITLE_GAP), px(8)))
        for idx in range(MAX_FILTER_HEROES):
            hero_row.columnconfigure(idx, weight=1, uniform='hero_card')
            cv = tk.Canvas(hero_row, height=px(120), width=px(88), highlightthickness=0, cursor='hand2')
            cv.grid(row=0, column=idx, sticky='nsew', padx=(0 if idx == 0 else px(BTN_GAP), 0))
            cv.bind('<Button-1>', lambda e, i=idx: self.on_hero_card_click(e, i))
            cv.bind('<Configure>', lambda _e, i=idx: self.render_hero_card(i))
            tip = Tip(cv, '')
            self._hero_card_canvases.append(cv)
            self._hero_card_tips.append(tip)
        controls_row = ttk.Frame(self.filter_card, style='CardInner.TFrame')
        controls_row.pack(fill='x', pady=(px(4), 0))
        self.filter_min_label = ttk.Label(controls_row, text='', style='Card.TLabel')
        self.filter_min_label.pack(side='left', anchor='n', padx=(0, px(BTN_GAP)), pady=(px(3), 0))
        self.filter_min_scale = SteppedSlider(controls_row, self.skin, from_=1,
                                              to=max(2, len(self.filter_heroes)),
                                              value=self.filter_min.get(),
                                              command=self.on_filter_min_slide)
        self.filter_min_scale.pack(side='left', fill='x', expand=True, padx=(0, px(16)))
        self.keep_streak_check = ttk.Checkbutton(controls_row, text=self.t('Keep win streak'),
                                                 variable=self.keep_streak, style='TCheckbutton',
                                                 command=self.persist_settings)
        self.keep_streak_check.pack(side='left', anchor='n', padx=(0, px(12)), pady=(px(3), 0))
        self.labels.append((self.keep_streak_check, 'Keep win streak'))
        self.clear_filter_btn = ttk.Button(controls_row, text=self.t('Clear all'),
                                           command=self.clear_filter_heroes, style='Arena.Card.TButton')
        self.clear_filter_btn.pack(side='right', anchor='n')
        self.labels.append((self.clear_filter_btn, 'Clear all'))
        self.hero_status_row = ttk.Frame(self.filter_card, style='CardInner.TFrame')
        self.hero_status_label = ttk.Label(self.hero_status_row, text='', style='CardMuted.TLabel')
        self.hero_status_label.pack(side='left')
        self.hero_retry_btn = ttk.Button(self.hero_status_row, text=self.t('Retry'), style='Arena.Card.TButton',
                                         command=lambda: self._start_hero_download(None))
        self.hero_retry_btn.pack(side='right')
        self.labels.append((self.hero_retry_btn, 'Retry'))
        self._load_hero_info_if_present()
        self.render_filter_panel()

        self.apply_theme()
        self.retranslate()
        self.show_hint()
        self.emu.show_source()
        if self.hub:
            self.emu.show_window_status()
            self.root.after(20, lambda: self.root.winfo_exists() and self.emu.find_game())
        else:
            self.emu.find_game()
        self.restore_history()
        self.update_controls()
        self.advanced.toggle()
        self.advanced.toggle()
        self.setup_hotkey(self.stop_hotkey)
        self.stop_button.configure(text=self.stop_text())
        if self.hub:
            self.hub.report(sound=self.sound)
        self.root.after(100, self.pump)

    def _tr(self, widget, key, **kw):
        self._texts.append((widget, key, kw))
        widget.configure(text=self.t(key, **kw))
        return widget

    def t(self, message, **kw):
        return translate(self.language, message, **kw)

    def palette(self):
        return PALETTES[self.theme]

    def idle_status(self):
        return IDLE_BATTLE if self.mode.get() == 'battle' else IDLE_NPC

    def section(self, parent, title, help_text=None):
        card = ttk.Frame(parent, style='Card.TFrame', padding=self.skin.pad(CARD_PAD))
        card.pack(fill='x', pady=(0, self.skin.px(CARD_GAP)))
        header = ttk.Frame(card, style='CardInner.TFrame')
        header.pack(fill='x')
        title_label = ttk.Label(header, text=self.t(title), style='Section.TLabel')
        title_label.pack(side='left')
        self.labels.append((title_label, title))
        if help_text:
            button = info_button(header, self.skin,
                                 lambda: show_help(self.root, self.skin.colors, self.t(title), self.t(help_text),
                                                   self.language),
                                 lang=lambda: self.language)
            button.pack(side='left', padx=(self.skin.px(INFO_GAP), 0))
            self.help_entries.append((button, title, help_text))
        content = ttk.Frame(card, style='CardInner.TFrame')
        content.pack(fill='x', pady=(self.skin.px(TITLE_GAP), 0))
        return content, header

    def number_row(self, parent, text, var, row):
        pady = (self.skin.px(FIELD_GAP) if row > 0 else 0, 0)
        label = ttk.Label(parent, text=self.t(text), style='Card.TLabel')
        label.grid(row=row, column=0, sticky='w', padx=(0, self.skin.px(BTN_GAP)), pady=pady)
        self.labels.append((label, text))
        entry = ttk.Entry(parent, textvariable=var, width=7, justify='right', validate='key', style='Arena.TEntry',
                          validatecommand=(parent.register(lambda val: re.fullmatch(r'\d*', val) is not None), '%P'))
        entry.grid(row=row, column=1, sticky='e', pady=pady)
        off = None
        if var is self.losses:
            off = lambda: self.mode.get() != 'battle'
        elif var is self.max_flags:
            off = lambda: not self.buy.get()
        elif var is self.max_refresh_gold:
            off = lambda: self.mode.get() != 'battle' or not self.buy_refresh_gold.get()
        hint = Placeholder(entry, var, self.t('no limit'), off=off)
        self.labels.append((hint.hint, 'no limit'))
        self._hints.append(hint)
        return label, entry

    def purchase_limit(self):
        value = self.max_flags.get()
        if not value:
            return None
        try:
            return max(0, int(value)) // FLAGS_PER_PURCHASE
        except ValueError:
            return 0

    def update_flag_cost(self):
        limit = self.purchase_limit()
        if limit is None:
            self.flag_cost.configure(text='', image='')
            self.flag_cost_tip.text = ''
        else:
            cost = limit * SKYSTONE_PER_PURCHASE
            text, rounded = compact_number(cost)
            self.flag_cost.configure(image=self.skystone_icon, text=f'≈{text}' if rounded else text)
            self.flag_cost_tip.text = self.t('Up to {n} Skystone', n=number(cost))

    def normalize_flags(self, event=None):
        limit = self.purchase_limit()
        if limit is not None:
            self.max_flags.set(str(limit * FLAGS_PER_PURCHASE))
        return limit

    def refresh_gold_limit(self):
        value = self.max_refresh_gold.get()
        if not value:
            return None
        try:
            return max(0, int(value))
        except ValueError:
            return 0

    def update_refresh_gold_cost(self):
        limit = self.refresh_gold_limit()
        if limit is None:
            self.refresh_gold_cost.grid_remove()
            self.gold_row.pack_configure(pady=(self.skin.px(FIELD_GAP), 0))
            self.refresh_gold_cost_tip.text = ''
        else:
            cost = limit * GOLD_PER_REFRESH
            text, rounded = compact_number(cost)
            self.refresh_gold_cost.configure(image=self.gold_icon,
                                             text=self.t('from {n} Gold', n=f'≈{text}' if rounded else text))
            self.refresh_gold_cost.grid()
            # The second line already keeps the field away from the one above; the open Advanced section needs the room.
            self.gold_row.pack_configure(pady=(self.skin.px(2), 0))
            self.refresh_gold_cost_tip.text = self.t('from {n} Gold', n=number(cost))

    def _load_hero_info_if_present(self):
        path = hero_art.heroes_path()
        if not os.path.isfile(path):
            path = hero_art.shipped_heroes_path()
        try:
            self._hero_info = hero_art.hero_info(heroes_file=path)
        except (OSError, ValueError):
            self._hero_info = {}

    def _hero_display_name(self, code):
        info = self._hero_info.get(code)
        return info['name'] if isinstance(info, dict) and info.get('name') else code

    def _elide_text(self, text, max_px, font):
        if font.measure(text) <= max_px:
            return text
        ellipsis = '…'
        lo, hi = 0, len(text)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if font.measure(text[:mid].rstrip() + ellipsis) <= max_px:
                lo = mid
            else:
                hi = mid - 1
        return (text[:lo].rstrip() + ellipsis) if lo > 0 else ellipsis

    def render_hero_card(self, idx):
        if idx >= len(self._hero_card_canvases):
            return
        cv = self._hero_card_canvases[idx]
        c = self.palette()
        px = self.skin.px
        w = max(px(72), cv.winfo_width() or cv.winfo_reqwidth())
        h = max(px(88), cv.winfo_height() or cv.winfo_reqheight())
        cv.delete('all')
        cv.configure(bg=c['card'])
        code = self.filter_heroes[idx] if idx < len(self.filter_heroes) else None
        busy = self.worker is not None or self._hero_downloading or self._hero_load_error
        r = px(CORNERS['control'])
        border = mix(c['card'], c['border'], 0.45) if busy else (c['accent'] if code else mix(c['card'], c['muted'], 0.65))
        fill = mix(c['bg'], c['card'], 0.5) if busy else (mix(c['card'], c['accent'], 0.08) if code else mix(c['card'], c['bg'], 0.35))
        bg_img = self.hero_pictures.tile(w, h, r, fill, border)
        cv.create_image(0, 0, anchor='nw', image=bg_img)
        if not code:
            cx, cy = w / 2, h / 2
            d = px(38)
            disc_back = mix(c['card'], c['bg'], 0.7)
            disc_edge = c['disabled'] if busy else mix(c['card'], c['muted'], 0.85)
            cv.create_image(cx, cy, image=self.hero_pictures.icon('', d, back=disc_back, edge=disc_edge))
            arm = px(7)
            plus_color = c['disabled'] if busy else c['muted']
            cv.create_line(cx - arm, cy, cx + arm, cy, fill=plus_color, width=max(1, px(2)))
            cv.create_line(cx, cy - arm, cx, cy + arm, fill=plus_color, width=max(1, px(2)))
            self._hero_card_tips[idx].text = ''
            cv.configure(cursor='' if busy else 'hand2')
            return
        # Filled card: round icon on top, thin 1px divider, hero name below, '×' top-right clear button.
        name = self._hero_display_name(code)
        div_y = int(h * 0.70)
        icon_d = max(px(36), min(px(58), div_y - px(18)))
        cv.create_image(w / 2, div_y / 2, image=self.hero_pictures.icon(code, icon_d, dim=busy))
        cv.create_line(px(8), div_y, w - px(8), div_y, fill=mix(c['card'], c['border'], 0.9), width=1)
        import tkinter.font as tkfont
        font_spec = self.skin.font(FONT_BODY)
        fnt = tkfont.Font(root=self.root, font=font_spec)
        shown = self._elide_text(name, max(px(24), w - px(12)), fnt)
        cv.create_text(w / 2, (div_y + h) / 2, text=shown, fill=c['disabled'] if busy else c['fg'],
                       font=font_spec, anchor='center')
        self._hero_card_tips[idx].text = name if shown != name else ''
        if not busy:
            bx, by = w - px(12), px(12)
            cr = px(8)
            cv.create_oval(bx - cr, by - cr, bx + cr, by + cr, fill=c['panel'], outline=c['border'],
                           width=1, tags=('clear_x',))
            cv.create_line(bx - px(3), by - px(3), bx + px(3), by + px(3), fill=c['muted'],
                           width=max(1, px(1)), tags=('clear_x',))
            cv.create_line(bx - px(3), by + px(3), bx + px(3), by - px(3), fill=c['muted'],
                           width=max(1, px(1)), tags=('clear_x',))
        cv.configure(cursor='' if busy else 'hand2')

    def render_filter_panel(self):
        count = len(self.filter_heroes)
        max_n = max(1, count)
        cur = max(1, min(int(self.filter_min.get()), max_n))
        self._syncing_slider = True
        try:
            self.filter_min.set(cur)
            self.filter_min_scale.configure(from_=1, to=max(2, count))
            self.filter_min_scale.set(cur)
        finally:
            self._syncing_slider = False
        self.filter_min_label.configure(text=self.t('Match at least: {n}', n=cur))
        busy = self.worker is not None or self.mode.get() != 'battle'
        self.filter_min_scale.configure(state='disabled' if (busy or count < 2) else 'normal')
        self.filter_min_label.state(['disabled' if (busy or count < 2) else '!disabled'])
        self.clear_filter_btn.configure(state='disabled' if (busy or count == 0) else 'normal')
        for idx in range(MAX_FILTER_HEROES):
            self.render_hero_card(idx)
        if self._hero_downloading:
            self.hero_status_label.configure(text=self.t('Loading hero data…'))
            self.hero_retry_btn.pack_forget()
            self.hero_status_row.pack(fill='x', pady=(px(4) if (px := self.skin.px) else 4, 0))
        elif self._hero_load_error:
            self.hero_status_label.configure(text=self.t('Could not download hero data.'))
            self.hero_retry_btn.pack(side='right')
            self.hero_status_row.pack(fill='x', pady=(self.skin.px(4), 0))
        else:
            self.hero_status_row.pack_forget()

    def on_filter_mode_change(self):
        self.persist_settings()

    def on_filter_min_slide(self, value):
        if self._syncing_slider:
            return
        max_n = max(1, len(self.filter_heroes))
        n = max(1, min(max_n, int(round(float(value)))))
        if n != self.filter_min.get():
            self.filter_min.set(n)
            self.filter_min_label.configure(text=self.t('Match at least: {n}', n=n))
            self.persist_settings()

    def clear_filter_heroes(self):
        if not self.filter_heroes:
            return
        self.filter_heroes.clear()
        self.filter_min.set(1)
        self.render_filter_panel()
        self.persist_settings()

    def set_filter_hero(self, idx, code):
        if code is None:
            if idx < len(self.filter_heroes):
                self.filter_heroes.pop(idx)
        elif code in self.filter_heroes:
            return
        elif idx < len(self.filter_heroes):
            self.filter_heroes[idx] = code
        elif len(self.filter_heroes) < MAX_FILTER_HEROES:
            self.filter_heroes.append(code)
        self.filter_min.set(max(1, min(self.filter_min.get(), max(1, len(self.filter_heroes)))))
        self.render_filter_panel()
        self.persist_settings()

    def on_hero_card_click(self, event, idx):
        if self.worker is not None or self._hero_downloading or self._hero_load_error:
            return
        px = self.skin.px
        cv = self._hero_card_canvases[idx]
        if idx < len(self.filter_heroes):
            w = cv.winfo_width() or cv.winfo_reqwidth()
            if event.x >= w - px(24) and event.y <= px(24):
                self.set_filter_hero(idx, None)
                return
        if not self._hero_info or not hero_art.has_round_icons():
            self._start_hero_download(idx)
            return
        self._open_hero_picker(idx)

    def _start_hero_download(self, open_slot):
        if self._hero_downloading:
            return
        self._hero_downloading = True
        self._hero_load_error = False
        self.render_filter_panel()

        def worker():
            try:
                hero_art.update_round_art(include_skins=True, log=lambda _msg: None)
                self.events.put(('hero_art_ok', open_slot))
            except Exception:
                self.events.put(('hero_art_err', None))

        Thread(target=worker, daemon=True).start()

    def _open_hero_picker(self, idx):
        current = self.filter_heroes[idx] if idx < len(self.filter_heroes) else None
        disabled = [c for i, c in enumerate(self.filter_heroes) if i != idx]
        heroes = sorted(((code, self._hero_display_name(code)) for code in self._hero_info),
                        key=lambda item: item[1].lower())
        HeroPickerDialog(
            self.root, self.hero_pictures, self.skin.px, self.palette(),
            self.t('Pick hero'), heroes, self._hero_info,
            lambda value, i=idx: self.set_filter_hero(i, value),
            dark=self.theme == 'dark', can_clear=current is not None,
            disabled_codes=disabled, tr=default_translator(self.language),
        )

    def show_hint(self):
        self.log_view.clear()
        self.log_view.add(self.t(HINT), 'info')
        self._showing_hint = True

    def render_bar(self):
        self.bar.show('sound', 'bell' if self.sound else 'bell_off', on=self.sound,
                      tip=self.t('Turn off sound' if self.sound else 'Turn on sound'))
        self.bar.show('pin', 'pin_off', on=False, enabled=False,
                      tip=self.t('Pin game is not available in Auto Arena yet'))
        self.bar.show('size', 'shrink', enabled=False,
                      tip=self.t('Compact tracker is not available in Auto Arena yet'))
        self.bar.show('theme', THEME_ICON[self.theme],
                      tip=self.t('Switch to light theme' if self.theme == 'dark' else 'Switch to dark theme'))

    def render_status_pill(self):
        style = PILL_STYLE.get(self.state, 'muted')
        label = PILL_TEXT.get(self.state, 'Ready')
        self.status_label.configure(text=status_text(self.t(label)), style=f'{style}.Pill.TLabel')

    def render_tiles(self):
        for key in ('battles', 'wins', 'losses'):
            val = self.totals[key]
            show_value(self.card_values[key], NO_DATA if val is None else number(val))
        show_value(self.card_values['time'], NO_DATA if self.elapsed is None else duration(self.elapsed))
        self.update_progress()

    def update_progress(self):
        def _pos(var):
            try:
                v = int(var.get().strip())
                return v if v > 0 else None
            except (ValueError, tk.TclError):
                return None

        parts = []
        max_b = _pos(self.battles)
        if max_b:
            parts.append(min(1.0, (self.totals['battles'] or 0) / max_b))
        max_m = _pos(self.minutes)
        if max_m:
            parts.append(min(1.0, (self.elapsed or 0) / (max_m * 60)))
        if self.mode.get() == 'battle':
            max_l = _pos(self.losses)
            if max_l:
                parts.append(min(1.0, (self.totals['losses'] or 0) / max_l))
        if self.state in ('running', 'stopping') and parts:
            val = max(parts)
        elif self.state == 'done' and parts:
            val = 1.0
        else:
            val = 0.0
        self.progress.configure(value=val)

    def _apply_slot_style(self, c):
        s, px = self.style, self.skin.px
        fr = px(CORNERS['control'])
        palette = tuple(sorted(c.items()))
        drawn = self._slot_drawn.get(palette)
        if drawn is None:
            fb = fr + px(2)
            fsize = 2 * fr + px(8)
            field_border = mix(c['card'], c['muted'], 0.75)
            track = mix(c['card'], c['bg'], 0.6)

            def tile(fill, border):
                return png_data(stretch(rounded_rect(fsize, fsize, fr, fill, border), fb, fb, px(72), px(48)))

            drawn = {
                'on': tile(mix(c['card'], c['accent'], 0.14), c['accent']),
                'on_hover': tile(mix(c['card'], c['accent'], 0.24), c['accent']),
                'on_pressed': tile(mix(c['card'], c['accent'], 0.32), c['accent']),
                'off': tile(track, field_border),
                'off_hover': tile(c['panel'], mix(field_border, c['fg'], 0.3)),
                'off_pressed': tile(mix(c['card'], c['border'], 0.45), mix(field_border, c['fg'], 0.5)),
                'on_disabled': tile(mix(c['card'], c['accent'], 0.10), mix(c['card'], c['accent'], 0.48)),
                'off_disabled': tile(mix(c['bg'], c['card'], 0.5), mix(c['card'], c['border'], 0.4)),
            }
            self._slot_drawn[palette] = drawn
        for name, data in drawn.items():
            if name in self._slot_images:
                self._slot_images[name].configure(data=data)
            else:
                self._slot_images[name] = tk.PhotoImage(master=self.root, name=f'arena_slot_{name}', data=data)
        imgs = self._slot_images
        if 'Arena.Slot.button' not in s.element_names():
            s.element_create(
                'Arena.Slot.button', 'image', imgs['off'],
                ('disabled', 'selected', imgs['on_disabled']),
                ('disabled', imgs['off_disabled']),
                ('pressed', 'selected', imgs['on_pressed']),
                ('active', 'selected', imgs['on_hover']),
                ('selected', imgs['on']),
                ('pressed', imgs['off_pressed']),
                ('active', imgs['off_hover']),
                border=fr, padding=px(2), width=0, height=0, sticky='nsew',
            )
        s.layout('Arena.Slot.TCheckbutton', [('Arena.Slot.button', {'sticky': 'nsew', 'children': [
            ('Checkbutton.padding', {'sticky': 'nsew', 'children': [
                ('Round.focus', {'sticky': '', 'children': [
                    ('Checkbutton.label', {'sticky': ''})]})]})]})])
        s.configure('Arena.Slot.TCheckbutton', background=c['card'], foreground=c['muted'],
                    font=self.skin.font(FONT_BODY), anchor='center',
                    padding=(px(6), px(1), px(6), px(2)))
        s.map('Arena.Slot.TCheckbutton',
              foreground=[('disabled', c['disabled']), ('selected', c['fg']), ('active', c['fg'])],
              background=[])

    def apply_theme(self):
        c = PALETTES[self.theme]
        s = self.style
        px = self.skin.px
        s.theme_use('clam')
        self.skin.apply(c)
        apply_base_styles(s, c, FONT)
        font = self.skin.font
        s.configure('Muted.TLabel', foreground=c['muted'])
        s.configure('Help.TLabel', background=c['card'], foreground=c['accent'], font=font(FONT_BODY + ('underline',)))
        s.configure('CardTitle.TLabel', background=c['card'], foreground=c['muted'], font=font(FONT_BODY))
        s.configure('CardValue.TLabel', background=c['card'], foreground=c['fg'], font=font(FONT_VALUE))
        s.map('TEntry', foreground=[('disabled', c['disabled'])])
        s.configure('TCombobox', background=c['bg'], foreground=c['fg'], padding=self.skin.tight(COMBO_PAD))
        extra = px(1)
        for name, (left, top, right, bottom) in (('Arena.TEntry', self.skin.tight(ENTRY_PAD)),
                                                 ('Arena.Card.TCombobox', self.skin.tight(COMBO_PAD)),
                                                 ('Arena.Card.TButton', self.skin.tight(BUTTON_PAD))):
            s.configure(name, padding=(left, top + extra, right, bottom + extra))
        s.configure('Arena.Seg.TRadiobutton', padding=(px(11), extra, px(11), 2 * extra))
        self._apply_slot_style(c)
        s.map('TCombobox', foreground=[('readonly', c['fg'])], selectbackground=[('readonly', c['panel'])],
              selectforeground=[('readonly', c['fg'])])
        s.configure('TNotebook.Tab', background=c['bg'], foreground=c['muted'], padding=self.skin.tight((12, 3, 12, 5)))
        s.configure('Run.Horizontal.TProgressbar', background=c['bg'], troughcolor=c['hover'], bordercolor=c['hover'],
                    thickness=self.skin.tight(6))
        s.map('TNotebook.Tab', foreground=[('selected', c['fg']), ('active', c['fg'])],
              padding=[('selected', s.lookup('TNotebook.Tab', 'padding'))])
        s.configure('Treeview', background=c['panel'], fieldbackground=c['panel'], foreground=c['fg'],
                    bordercolor=c['panel'], lightcolor=c['panel'], darkcolor=c['panel'], rowheight=px(20))
        s.map('Treeview', background=[('selected', c['accent'])], foreground=[('selected', c['accent_fg'])])
        s.configure('Treeview.Heading', background=c['panel'], foreground=c['muted'], bordercolor=c['card_line'],
                    lightcolor=c['panel'], darkcolor=c['panel'], relief='flat', font=font(FONT_BODY))
        s.map('Treeview.Heading', background=[('active', c['hover'])])
        s.configure('Empty.TLabel', background=c['panel'], foreground=c['muted'])
        s.configure('TScrollbar', background=c['panel'], troughcolor=c['panel'], bordercolor=c['panel'],
                    lightcolor=c['panel'], darkcolor=c['panel'])
        self.root.configure(background=c['bg'])
        self.log_box.configure(background=c['panel'], foreground=c['fg'], insertbackground=c['fg'],
                               selectbackground=c['accent'], selectforeground=c['accent_fg'])
        for tag, key in LOG_COLORS.items():
            if tag == 'win':
                self.log_box.tag_configure(tag, foreground=c[key], font=font(FONT_BODY + ('bold',)))
            else:
                self.log_box.tag_configure(tag, foreground=c[key])
        for box in (self.lang_box, self.device_box):
            color_dropdown(box, c)
        dark_title_bar(self.root, self.theme == 'dark')
        self.advanced.show()
        self.emu.show_window_status()
        for hint in self._hints:
            hint.refresh()
        self.render_bar()
        self.render_status_pill()
        self.render_tiles()
        self.filter_min_scale.set_colors(c)
        self.render_filter_panel()
        if self.hub:
            self.hub.report(theme=self.theme)

    def set_theme(self, theme):
        if theme in PALETTES and theme != self.theme:
            self.theme = theme
            self.apply_theme()
            self.persist_settings()

    def toggle_theme(self):
        if self.hub and self.hub.request_theme_toggle():
            return
        new_theme = 'light' if self.theme == 'dark' else 'dark'
        if self.hub:
            self.set_theme(new_theme)
        else:
            theme_transition(self.root, lambda: self.set_theme(new_theme))

    def set_sound(self, value, from_hub=False):
        value = bool(value)
        if from_hub and value == self.sound:
            return
        self.sound = value
        self.render_bar()
        self.persist_settings()
        if self.hub:
            self.hub.report(sound=value)
        if not from_hub and value:
            play_sound(True)

    def toggle_sound(self):
        self.set_sound(not self.sound, from_hub=False)

    def change_language(self):
        codes = list(LANGUAGES)
        idx = self.lang_box.current()
        if 0 <= idx < len(codes):
            self.set_language(codes[idx])

    def set_language(self, language):
        if language not in LANGUAGES:
            return
        self.language = language
        self.lang_box.current(list(LANGUAGES).index(language))
        self.retranslate()
        self.persist_settings()

    def retranslate(self):
        for widget, text in self.labels:
            widget.configure(text=self.t(text))
        for widget, key, kw in self._texts:
            widget.configure(text=self.t(key, **kw))
        self.tabs.tab(0, text=self.t('Log'))
        self.tabs.tab(1, text=self.t('History'))
        for name, heading, _ in HISTORY_COLUMNS:
            self.history.heading(name, text=self.t(heading))
        self.stop_button.configure(text=self.stop_text())
        if self.capturing_hotkey:
            self.hotkey_btn.configure(text=self.t('Press keys... (Esc: cancel)'))
        else:
            self.hotkey_btn.configure(text=hotkey_text(self.stop_hotkey))
        self.show_title()
        self.update_flag_cost()
        self.update_refresh_gold_cost()
        self.render_filter_panel()
        self.emu.show_window_status()
        for hint in self._hints:
            hint.refresh()
        self.render_bar()
        self.render_status_pill()
        self.set_status(self.status_message)
        if self._showing_hint:
            self.show_hint()
        self.restore_history()

    def set_status(self, message):
        self.status_message = message
        self.status.configure(text=self.t(message))

    def show_title(self):
        self.root.title(TITLE + ' - ' + self.t('src_emulator' if self.emu.emulator_mode() else 'src_steam'))

    def show_steam_status(self):
        c = self.palette()
        if not self.emu.window_found:
            self.win_label.configure(text=self.t('win_missing'), foreground=c['bad'])
        elif self.emu.window.minimized():
            self.win_label.configure(text=self.t('win_minimized'), foreground=c['warn'])
        else:
            w, h = self.emu.window.client_size()
            self.win_label.configure(text=self.t('win_found', w=w, h=h), foreground=c['ok'])

    def write_log(self, message, level='info'):
        self._showing_hint = False
        self.log_view.add(message, level)

    def fit_window(self):
        self.root.update_idletasks()
        for hint in self._hints:
            hint.refresh()

    def stop_text(self):
        if self.hotkey_handle is not None:
            return self.t('Stop ({hotkey})').format(hotkey=hotkey_text(self.stop_hotkey))
        return self.t('Stop')

    def setup_hotkey(self, name):
        try:
            new = Hotkey(name, lambda: self.events.put(('stop', None)))
        except (HotkeyTaken, OSError):
            self._showing_hint = False
            self.log_view.add(self.t('{hotkey} is already used by another program.').format(
                hotkey=hotkey_text(name)), 'warn')
            return False
        if self.hotkey_handle is not None:
            try:
                self.hotkey_handle.remove()
            except Exception:
                pass
        self.hotkey_handle = new
        return True

    def capture_hotkey(self):
        if self.capturing_hotkey:
            return
        self.capturing_hotkey = True
        self.hotkey_btn.configure(text=self.t('Press keys... (Esc: cancel)'))
        self.hotkey_btn.focus_set()
        self.missed_key_watch = MissedKeyWatch(self.hotkey_btn, self.pick_hotkey)

    def end_hotkey_capture(self):
        self.capturing_hotkey = False
        if self.missed_key_watch is not None:
            self.missed_key_watch.stop()
            self.missed_key_watch = None
        self.hotkey_btn.configure(text=hotkey_text(self.stop_hotkey))

    def on_hotkey_key(self, event):
        return handle_capture_key(self, event)

    def pick_hotkey(self, name):
        if not name:
            self._showing_hint = False
            self.log_view.add(self.t('Unsupported key.'), 'warn')
        elif not hotkey_ok(name):
            self._showing_hint = False
            self.log_view.add(self.t('Use F1-F24, Scroll Lock, or add Ctrl/Alt to {hotkey}.').format(
                hotkey=hotkey_text(name)), 'warn')
        elif (name != self.stop_hotkey or self.hotkey_handle is None) and self.setup_hotkey(name):
            self.stop_hotkey = name
            self.persist_settings()
            self.stop_button.configure(text=self.stop_text())
            self._showing_hint = False
            self.log_view.add(self.t('Stop hotkey changed to {hotkey}.').format(
                hotkey=hotkey_text(name)), 'info')
        self.end_hotkey_capture()

    def open_report(self, kind='bug', run_id=None):
        if kind not in ('bug', 'idea'):
            return None
        return report.open_report(self.root, kind, self.report_ctx, self.skin.colors, self.language, run_id=run_id)

    def report_runs(self):
        return run_records.all_runs(str(self.logs),
                                    run_records.table_rows(self.read_history(limit=None)),
                                    running=self.worker is not None)

    def report_details(self):
        return [(label, self.emu.hide_devices(str(value)))
                for label, value in (('Source', self.source.get()),
                                     ('Mode', self.mode.get()),
                                     ('Run state', 'running' if self.worker is not None else 'idle'))]

    def report_run(self, selected=None):
        return [(label, self.emu.hide_devices(value))
                for label, value in run_records.stop_lines(self.report_runs(), VERSION, selected=selected)]

    def report_files(self, selected=None):
        return run_records.log_files(str(self.logs), self.report_runs(), selected=selected)

    def report_pictures(self, selected=None):
        return run_records.pictures(str(self.logs), self.report_runs(), selected=selected)

    def report_run_choices(self, lang, include_id=None):
        return run_records.run_choices(self.report_runs(), lang, include_id=include_id)

    def report_ctx_for_run(self, run_id):
        ctx = dict(self.report_ctx)
        ctx['run_details'] = lambda r=run_id: self.report_run(selected=r)
        ctx['make_file'] = lambda r=run_id: self.report_files(selected=r)
        ctx['game_pictures'] = lambda r=run_id: self.report_pictures(selected=r)
        return ctx

    def history_busy(self):
        return self.worker is not None

    def update_history_buttons(self):
        history_ui.update_buttons(self, self.history_busy(), self.t)

    def on_history_select(self):
        history_ui.on_select(self)

    def forget_history_undo(self):
        history_ui.forget_undo(self)

    def history_menu(self, event):
        return history_ui.show_menu_with_delete(self, event, self.history_busy(), self.t)

    def ask_delete_all(self):
        return history_ui.confirm_delete_all(self, self.history_total_runs, self.t)

    def delete_selected_history(self):
        selected = self.history.selection()
        if self.history_busy() or not selected:
            return
        self.delete_history_rows([self.history_rows[iid] for iid in selected if iid in self.history_rows], undo=True)

    def delete_all_history(self):
        if self.history_busy() or not self.history_rows or not self.ask_delete_all():
            return
        self.delete_history_rows(self.read_history(limit=None), undo=True)

    def delete_history_rows(self, rows, undo=True):
        history_ui.delete_rows(
            self, rows, busy=self.history_busy(),
            delete_fn=lambda target: history_ui.delete_csv_history_all(str(self.history_path), target),
            reload_fn=lambda: self.restore_history(select_first=False),
            translate=self.t, undo=undo, locked_key='err_history_locked')

    def undo_history_delete(self):
        history_ui.undo_delete(
            self, busy=self.history_busy(),
            restore_fn=history_ui.restore_csv_history_all,
            reload_fn=lambda: self.restore_history(select_first=False),
            translate=self.t, locked_key='err_history_locked')

    def report_selected_history(self):
        selected = self.history.selection()
        if len(selected) != 1:
            return
        run_id = run_records.find_run_id(self.report_runs(), self.history_run_ids.get(selected[0]))
        self.open_report('bug', run_id=run_id)

    def copy_log(self):
        text = self.log_view.text()
        if not text:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.log_copied_label.configure(text=self.t('Copied'))
        if self._copied_job is not None:
            self.root.after_cancel(self._copied_job)
        self._copied_job = self.root.after(2000, self.clear_copied_feedback)

    def clear_copied_feedback(self):
        self._copied_job = None
        self.log_copied_label.configure(text='')

    def clear_log(self):
        self._showing_hint = False
        self.log_view.clear()

    def open_data_folder(self):
        try:
            self.data.mkdir(parents=True, exist_ok=True)
            os.startfile(str(self.data))
        except OSError as e:
            self.log_view.add(self.t('err_open_data', e=e), 'warn')

    def on_slot_var_change(self, *_args):
        if not self._syncing_slots and self.mode.get() == 'battle':
            self.player_slots = [i for i, var in enumerate(self.slot_vars) if var.get()]

    def sync_slot_vars(self):
        active = self.player_slots if self.mode.get() == 'battle' else ()
        self._syncing_slots = True
        try:
            for idx, var in enumerate(self.slot_vars):
                var.set(idx in active)
        finally:
            self._syncing_slots = False

    def on_mode_change(self):
        self.sync_slot_vars()
        self.update_controls()
        if self.worker is None and self.status_message in (IDLE_NPC, IDLE_BATTLE):
            self.set_status(self.idle_status())
        self.persist_settings()

    def update_controls(self):
        busy = self.worker is not None
        enabled = 'disabled' if busy else 'normal'
        for field in self.fields:
            field.configure(state=enabled)
        for widget, normal_state in self._lockable:
            widget.configure(state='disabled' if busy else normal_state)
        for button in self.mode_buttons:
            button.configure(state=enabled)
        battle_ready = not busy and self.mode.get() == 'battle'
        slot_state = 'normal' if battle_ready else 'disabled'
        self.losses_entry.configure(state=slot_state)
        self.losses_label.state(['!disabled' if battle_ready else 'disabled'])
        for check in self.slot_checks:
            check.configure(state=slot_state)
        self.slot_label.state(['!disabled' if battle_ready else 'disabled'])
        self.buy_refresh_gold_check.configure(state=slot_state)
        gold_ready = battle_ready and self.buy_refresh_gold.get()
        self.refresh_gold_field.configure(state='normal' if gold_ready else 'disabled')
        for label in (self.refresh_gold_label, self.refresh_gold_cost):
            label.state(['!disabled' if gold_ready else 'disabled'])
        for button in self.filter_mode_buttons:
            button.configure(state=slot_state)
        self.keep_streak_check.configure(state=slot_state)
        if self.mode.get() == 'battle':
            self.filter_card.grid()
            self.right_body.rowconfigure(0, weight=1, uniform='')
            self.right_body.rowconfigure(1, weight=0, uniform='')
        else:
            self.filter_card.grid_remove()
            self.right_body.rowconfigure(0, weight=1, uniform='')
            self.right_body.rowconfigure(1, weight=0, uniform='')
        self.render_filter_panel()
        buy_ready = self.buy.get() and not busy
        self.purchase_field.configure(state='normal' if buy_ready else 'disabled')
        for label in (self.purchase_label, self.flag_cost):
            label.state(['!disabled' if buy_ready else 'disabled'])
        self.emu.update_device_box()
        for hint in self._hints:
            hint.refresh()
        self.start_button.configure(state=enabled)
        if self.hub:
            self.hub.report(busy=busy)
        if busy:
            self.start_button.pack_forget()
            self.stop_button.pack(fill='x')
        else:
            self.stop_button.pack_forget()
            self.start_button.pack(fill='x')
        if hasattr(self, 'history_reason'):
            self.show_history_reason()

    def settings_dict(self):
        limit = self.purchase_limit()
        gold_limit = self.refresh_gold_limit()
        slots = list(self.player_slots)
        return {
            'source': self.source.get(),
            'mode': self.mode.get(),
            'slots': slots,
            'battles': self.battles.get(),
            'minutes': self.minutes.get(),
            'losses': self.losses.get(),
            'max_purchases': '' if limit is None else str(limit),
            'quick': self.quick.get(),
            'buy': self.buy.get(),
            'buy_refresh_gold': self.buy_refresh_gold.get(),
            'max_refresh_gold': '' if gold_limit is None else str(gold_limit),
            'filter_mode': self.filter_mode.get(),
            'filter_heroes': list(self.filter_heroes),
            'filter_min': int(self.filter_min.get()),
            'keep_streak': self.keep_streak.get(),
            'sound': self.sound,
            'theme': self.theme,
            'language': self.language,
            'stop_hotkey': self.stop_hotkey,
            'adb_serial': self.emu.adb_var.get().strip(),
            'emulator_choice': list(self.emu.emulator_choice),
            'auto_restore': bool(self.restore_var.get()),
        }

    def persist_settings(self):
        return save_json(self.settings, self.settings_dict())

    def check_admin(self):
        if self.emu.source_var.get() != 'steam':
            return True
        if not self.steam_window.alive():
            self.steam_window.find()
        return check_steam_admin(
            self.root, self.steam_window, self.language, hub=self.hub,
            on_decline=lambda msg: self.set_status(msg),
            on_close=self.close,
            ask=messagebox.askyesno, error=messagebox.showerror,
            frozen_args='--run auto-arena/app.py' if os.environ.get('ARKYSUITE_DATA') else None,
        )

    def begin(self):
        if self.worker is not None:
            return
        if getattr(self.root, 'blocked', None):
            self.set_status('Another tool is running.')
            return
        if self.emu.source_var.get() == 'steam' and not self.check_admin():
            return
        purchases = self.normalize_flags()
        mode = self.mode.get()
        slots = tuple(i for i, var in enumerate(self.slot_vars) if var.get())
        if mode == 'battle' and not slots:
            self.set_status('Select at least one opponent slot.')
            return
        filter_codes = tuple(self.filter_heroes) if mode == 'battle' else ()
        if filter_codes:
            missing = validate_icons(filter_codes)
            if missing:
                names = ', '.join(self._hero_display_name(c) for c in missing)
                self.set_status(self.t('Missing icon for selected hero(es): {names}. Download hero data first.',
                                       names=names))
                return

        def limit(var, scale=1):
            value = var.get()
            return int(value) * scale if value else None

        try:
            options = Options(limit(self.battles), limit(self.minutes, 60),
                              limit(self.losses) if mode == 'battle' else None,
                              self.quick.get(), self.buy.get(), purchases,
                              mode=mode, allowed_slots=slots if mode == 'battle' else (NPC_SLOT,),
                              buy_refresh_gold=self.buy_refresh_gold.get() if mode == 'battle' else False,
                              max_refresh_gold=self.refresh_gold_limit(),
                              keep_streak=self.keep_streak.get() if mode == 'battle' else False,
                              filter_mode=self.filter_mode.get(),
                              filter_heroes=filter_codes,
                              filter_min=int(self.filter_min.get()) if filter_codes else 1)
        except ValueError:
            self.set_status('Enter valid limits.')
            return
        if not self.persist_settings():
            self.set_status('Could not save settings.')
            return
        with TapRight() as right:
            if right:
                self.begin_run(right, options)
            else:
                self.set_status('Another tool is running.')

    def begin_run(self, right, options):
        self.clear_log()
        self.totals = {'battles': 0, 'wins': 0, 'losses': 0}
        self.elapsed = 0.0
        self.run_started = monotonic()
        self.state = 'running'
        self.render_status_pill()
        self.render_tiles()
        self.progress.configure(value=0.0)
        self.set_status('Looking for game…')
        self.stop.clear()
        platform = self.emu.source_var.get()
        adb_serial = (self.emu.adb_var.get().strip()
                      or (self.emu.emulator_choice[1] if len(self.emu.emulator_choice) >= 2 else ''))
        self.worker = Thread(target=self.work, args=(platform, options, self.language, adb_serial), daemon=True)
        self.forget_history_undo()
        self.update_controls()
        self.worker.start()
        right.until(self.worker)

    def _read_legacy_hidden_ids(self):
        try:
            parsed = json.loads(self.legacy_hidden_path.read_text(encoding='utf-8-sig'))
        except (OSError, ValueError, UnicodeDecodeError):
            return set()
        if not isinstance(parsed, list):
            return set()
        return {str(item) for item in parsed if isinstance(item, str)}

    def _migrate_history_from_logs(self):
        if self.history_path.exists() or not self.logs.is_dir():
            return
        hidden = self._read_legacy_hidden_ids()
        rows = []
        for file in sorted(self.logs.glob('run_*.log')):
            if file.stem in hidden:
                continue
            try:
                started = datetime.strptime(file.stem, 'run_%Y%m%d_%H%M%S')
            except ValueError:
                continue
            rec = parse_end_record(file)
            if not rec:
                continue
            rows.append({
                'started': f'{started:%Y-%m-%d %H:%M:%S}',
                'minutes': f"{rec['after'] / 60:.1f}",
                'battles': rec['battles'],
                'wins': rec['wins'],
                'losses': rec['losses'],
                'purchases': rec['purchases'],
                'refreshes': rec['refreshes'],
                'mode': rec['mode'],
                'outcome': rec['result'],
                'code': rec['code'],
                'result': REASONS.get(rec['code'], 'The game screen could not be verified'),
            })
        if not rows:
            return
        tmp = self.history_path.with_suffix('.csv.tmp')
        try:
            self.logs.mkdir(parents=True, exist_ok=True)
            with open(tmp, 'w', newline='', encoding='utf-8') as handle:
                writer = csv.DictWriter(handle, fieldnames=HISTORY_FIELDS)
                writer.writeheader()
                writer.writerows(rows)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, self.history_path)
        except OSError:
            pass
        finally:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass

    def read_history(self, limit=200):
        self._migrate_history_from_logs()
        return history_ui.read_csv_history(str(self.history_path), limit=limit)

    def write_history(self, started_dt, elapsed, result, mode, outcome, code, message, log=None, language=None):
        row = {
            'started': f'{started_dt:%Y-%m-%d %H:%M:%S}',
            'minutes': f'{elapsed / 60:.1f}',
            'battles': getattr(result, 'battles', 0),
            'wins': getattr(result, 'wins', 0),
            'losses': getattr(result, 'losses', 0),
            'purchases': getattr(result, 'purchases', 0),
            'refreshes': getattr(result, 'refreshes', 0),
            'free_refreshes': getattr(result, 'free_refreshes', 0),
            'gold_refreshes': getattr(result, 'gold_refreshes', 0),
            'gold_spent': getattr(result, 'gold_spent', 0),
            'mode': mode,
            'outcome': outcome or '',
            'code': code or '',
            'result': message or '',
        }
        on_pending = ((lambda p: log.log(translate(language or self.language, 'log_history_pending', path=p), 'warn'))
                      if log is not None else None)
        history_ui.append_csv_history(str(self.history_path), HISTORY_FIELDS, row, on_pending=on_pending)

    def save_stop_image(self, img, tag, source, vision, log):
        if img is None:
            return None
        import cv2
        path = self.logs / f'{datetime.now():%Y%m%d_%H%M%S}_{tag}.png'
        try:
            self.logs.mkdir(parents=True, exist_ok=True)
            ok, encoded = cv2.imencode('.png', img)
            if ok:
                encoded.tofile(str(path))
            raw = getattr(source, 'last_raw', None)
            if raw is not None and raw.shape[:2] != img.shape[:2]:
                ok_raw, encoded_raw = cv2.imencode('.png', raw)
                if ok_raw:
                    encoded_raw.tofile(str(path)[:-4] + '_raw.png')
            raw_part = f' raw={raw.shape[1]}x{raw.shape[0]}' if raw is not None and raw.shape[:2] != img.shape[:2] else ''
            log.trace(lambda: f'[diag] {tag} frame={img.shape[1]}x{img.shape[0]}{raw_part} {vision.diagnose(img)}')
        except OSError:
            return None
        return path

    def _game_description(self, platform, source):
        if platform == 'emulator':
            w, h = getattr(source, 'size', (0, 0))
            return f'{source.emulator} ({device_text(source.serial)}, {w} × {h})'
        w, h = source.client_size() if hasattr(source, 'client_size') and source.alive() else (0, 0)
        return f'Steam ({w} × {h})'

    def work(self, platform, options, language, adb_serial=''):
        source = None
        log = None
        diag_buf = DiagBuffer(RECENT_FRAMES, RECENT_EVERY)
        vision = None
        result = None
        started_dt = datetime.now()
        run_id = f'{started_dt:%Y%m%d_%H%M%S}'
        started = monotonic()
        outcome = 'failed'
        try:
            source = find_source(platform, adb_serial) if adb_serial else find_source(platform)
            if source is None:
                self.events.put(('status', 'Game not found or unavailable.'))
                return
            filename = self.logs / f'run_{run_id}.log'
            game_desc = self._game_description(platform, source)
            start_log(filename, VERSION, TITLE, game_desc, language,
                      ', '.join(f'{key}={value}' for key, value in vars(options).items()))
            log = SessionLog(filename, self.events)
            log.win = source
            self.events.put(('status', FIGHTING))
            log.log(translate(language, 'Players mode started.' if options.mode == 'battle' else 'NPC mode started.'))
            gate = usage_stats.for_run('auto-arena')
            vision = ArenaVision(ROOT / 'assets')
            active_filter = (HeroFilter(options.filter_heroes, mode=options.filter_mode,
                                        min_match=options.filter_min)
                             if options.mode == 'battle' and options.filter_heroes else None)
            result = run_arena(
                vision,
                source,
                options,
                self.stop,
                log,
                lambda: gate(platform),
                on_update=lambda run: self.events.put(('counts', (run.battles, run.wins, run.losses))),
                diag_buf=diag_buf,
                on_buy_flags=lambda _run, price, currency: log.log(
                    translate(language, 'Bought {flags} flags ({price} {currency}).',
                              flags=FLAGS_PER_PURCHASE, price=price, currency=currency),
                    'win',
                ),
                on_refresh_gold=lambda _run, spent: log.log(
                    translate(language, 'Refreshed with Gold ({gold} Gold).', gold=number(spent)),
                    'win',
                ),
                on_wait=lambda waiting: self.events.put(('status', WAITING if waiting else FIGHTING)),
                hero_filter=active_filter,
                on_minimized=lambda: log.log(
                    translate(language, 'The game is minimized: the run waits until you open it again.'), 'warn'),
            )
            elapsed = monotonic() - started
            message = REASONS.get(result.stop_reason, 'The game screen could not be verified')
            complete = result.stop_reason in ('BATTLE_LIMIT', 'TIME_LIMIT', 'LOSS_LIMIT', 'OUT_OF_FLAGS', 'NO_OPPONENT')
            outcome = 'done' if complete else 'stopped' if result.stop_reason == 'STOPPED' else 'failed'
            totals = {
                'battles': getattr(result, 'battles', 0),
                'wins': getattr(result, 'wins', 0),
                'losses': getattr(result, 'losses', 0),
                'purchases': getattr(result, 'purchases', 0),
                'refreshes': getattr(result, 'refreshes', 0),
                'free_refreshes': getattr(result, 'free_refreshes', 0),
                'gold_refreshes': getattr(result, 'gold_refreshes', 0),
                'gold_spent': getattr(result, 'gold_spent', 0),
            }
            level = 'done' if outcome == 'done' else 'warn' if outcome == 'stopped' else 'error'
            log.log(translate(language, message), level)
            unproven = getattr(result, 'unproven_purchase', None)
            if unproven:
                log.log(translate(language, 'The last purchase was tapped but not verified, so it is not counted: {price} {currency}.',
                                  price=number(unproven[1]), currency=unproven[2]), 'warn')
            if options.mode == 'battle':
                log.log(translate(language, SUMMARY_BATTLE).format(
                    battles=totals['battles'], wins=totals['wins'], losses=totals['losses'],
                    purchases=totals['purchases'], free=totals['free_refreshes'],
                    gold=totals['gold_refreshes'], spent=number(totals['gold_spent']),
                ), 'info')
            else:
                log.log(translate(language, SUMMARY).format(**totals), 'info')
            if outcome == 'failed':
                log.trace_window()
                log.trace(lambda: f'last screen {result.last_screen} for '
                                  f'{max(0.0, monotonic() - result.last_screen_at):.1f} s, {diag_buf.still()}')
                if result.last_image is not None:
                    self.save_stop_image(result.last_image, result.stop_reason.lower(), source, vision, log)
                folder = diag_buf.dump(str(self.diag_dir / f'run_{run_id}'), str(self.diag_dir), DIAG_KEEP_RUNS)
                if folder:
                    log.log(translate(language, 'Saved {n} recent frames to {folder}.',
                                      n=len(diag_buf.recent), folder=folder))
            elif outcome == 'stopped':
                diag_buf.dump(str(self.diag_dir / f'stopped_{run_id}'), str(self.diag_dir),
                              DIAG_KEEP_RUNS, STOPPED_FRAMES)
            log.trace_end(outcome, result.stop_reason, elapsed, **totals)
            self.write_history(started_dt, elapsed, result, options.mode, outcome, result.stop_reason,
                               translate(language, message), log=log, language=language)
            self.events.put(('counts', (result.battles, result.wins, result.losses)))
            self.events.put(('status', message))
        except Exception as error:
            elapsed = monotonic() - started
            if log:
                log.trace_stop(error)
                log.trace_crash(error)
                diag_buf.dump(str(self.diag_dir / f'run_{run_id}'), str(self.diag_dir), DIAG_KEEP_RUNS)
                log.trace_end('failed', 'UNEXPECTED_ERROR', elapsed)
            self.write_history(started_dt, elapsed, result, options.mode, 'failed', 'UNEXPECTED_ERROR',
                               translate(language, 'Unexpected error: {err}', err=repr(error)),
                               log=log, language=language)
            report_error(type(error), error, error.__traceback__)
            self.events.put(('status', 'The game screen could not be verified'))
        finally:
            try:
                if source is not None:
                    source.close()
            finally:
                self.events.put(('finish', (outcome, monotonic() - started)))

    def restore_history(self, select_first=True):
        selected = self.history.selection()
        selected_id = selected[0] if selected else None
        for item in self.history.get_children():
            self.history.delete(item)
        self.history_reasons = {}
        self.history_rows = {}
        self.history_run_ids = {}
        rows = self.read_history(limit=None)
        self.history_total_runs = len(rows)

        def as_int(row, key):
            try:
                return int(row.get(key) or 0)
            except ValueError:
                return 0

        total_battles = sum(as_int(row, 'battles') for row in rows)
        total_wins = sum(as_int(row, 'wins') for row in rows)
        total_losses = sum(as_int(row, 'losses') for row in rows)
        for row in rows[:200]:
            outcome = row.get('outcome', '')
            code = row.get('code', '')
            result_label = self.t(RESULT_TEXT.get(outcome, 'Error'))
            iid = self.history.insert('', 'end', values=(
                row.get('started', '')[:16],
                row.get('minutes', ''),
                number(as_int(row, 'battles')),
                number(as_int(row, 'wins')),
                number(as_int(row, 'losses')),
                result_label,
            ))
            self.history_reasons[iid] = (self.t(REASONS[code]) if code in REASONS
                                         else (row.get('result') or self.t('The game screen could not be verified')))
            self.history_rows[iid] = row
            self.history_run_ids[iid] = row.get('started', '')
        if rows:
            self.history_empty.place_forget()
            self.history_totals.configure(text=self.t(HISTORY_TOTALS).format(
                runs=number(len(rows)),
                battles=number(total_battles),
                wins=number(total_wins),
                losses=number(total_losses),
            ))
            if selected_id and self.history.exists(selected_id):
                self.history.selection_set(selected_id)
            elif select_first and not self.history_note:
                self.history.selection_set(self.history.get_children()[0])
            self.show_history_reason()
        else:
            self.history_totals.configure(text='')
            self.history_reason.configure(text='')
            self.show_history_reason()
            self.history_empty.place(in_=self.history, relx=.5, rely=.5, anchor='center')

    def show_history_reason(self):
        history_ui.show_reason_with_undo(self, self.history_busy(), '', self.t)

    def pump(self):
        if self.worker is not None and self.run_started is not None:
            self.elapsed = monotonic() - self.run_started
            show_value(self.card_values['time'], duration(self.elapsed))
            self.update_progress()
        try:
            while True:
                event, payload = self.events.get_nowait()
                if event == 'log':
                    self._showing_hint = False
                    self.log_view.add(*payload)
                elif event == 'counts':
                    battles, wins, losses = payload
                    self.totals = {'battles': battles, 'wins': wins, 'losses': losses}
                    self.render_tiles()
                elif event == 'stop':
                    self.stop.set()
                elif event == 'status':
                    self.set_status(payload)
                elif event == 'hero_art_ok':
                    self._hero_downloading = False
                    self._hero_load_error = False
                    self._load_hero_info_if_present()
                    self.render_filter_panel()
                    if payload is not None and self.worker is None and self.mode.get() == 'battle':
                        self._open_hero_picker(payload)
                elif event == 'hero_art_err':
                    self._hero_downloading = False
                    self._hero_load_error = True
                    self.render_filter_panel()
                elif event == 'finish':
                    outcome, elapsed = payload
                    self.worker = None
                    self.run_started = None
                    self.elapsed = elapsed
                    self.state = outcome if outcome in PILL_STYLE else 'failed'
                    if self.closing:
                        self.cleanup_hotkey()
                        self.root.destroy()
                        return
                    if self.sound and outcome != 'stopped':
                        play_sound(outcome == 'done')
                    self.render_status_pill()
                    self.render_tiles()
                    self.restore_history()
                    self.update_controls()
        except Empty:
            pass
        self.root.after(100, self.pump)

    def cleanup_hotkey(self):
        if self.missed_key_watch is not None:
            self.missed_key_watch.stop()
            self.missed_key_watch = None
        if self.hotkey_handle is not None:
            try:
                self.hotkey_handle.remove()
            except Exception:
                pass
            self.hotkey_handle = None

    def close(self):
        global _APP
        if self.worker is None:
            self.cleanup_hotkey()
            self.emu.close()
            if _APP is self:
                _APP = None
            self.root.destroy()
        else:
            self.closing = True
            self.stop.set()
            return False


@error_reports.captured_after('auto-arena')
def report_error(exc, value, tb):
    logs_dir = _APP.logs if _APP is not None else Path(default_dir()) / TOOL / 'logs'
    try:
        logs_dir.mkdir(parents=True, exist_ok=True)
        with open(logs_dir / 'app_error.log', 'a', encoding='utf-8') as handle:
            handle.write(f'--- {datetime.now():%Y-%m-%d %H:%M:%S}\n{"".join(traceback.format_exception(exc, value, tb))}')
    except OSError:
        pass
    error = ''.join(traceback.format_exception_only(exc, value)).strip()
    try:
        asked = _APP is not None and report.ask_after_error(
            _APP.root, _APP.report_ctx, _APP.skin.colors, _APP.language, error)
    except Exception:
        asked = False
    if not asked:
        lang = _APP.language if _APP is not None else 'en'
        messagebox.showerror(translate(lang, 'title_error'),
                             f"{value!r}\n{translate(lang, 'Details: logs\\app_error.log')}")


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (OSError, AttributeError):
        pass
    instance = single_instance('Local\\ArkysuiteAutoArena', [TITLE])
    if instance is None:
        return
    root = EmbeddedRoot(*sys.argv[2:4]) if sys.argv[1:2] == ['--embed'] else tk.Tk()
    use_logo(root, str(ROOT.parent))
    root.report_callback_exception = report_error
    App(root)
    root.mainloop()


if __name__ == '__main__':
    main()
