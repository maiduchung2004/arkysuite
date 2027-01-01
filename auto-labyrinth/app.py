from __future__ import annotations

import ctypes
import os
import queue
import re
import sys
import tkinter as tk
import traceback
from dataclasses import asdict
from datetime import datetime
from tkinter import ttk

SHARED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared')
if SHARED not in sys.path:
    sys.path.append(SHARED)

import numpy_threads

numpy_threads.limit(1)
from adb_game import detect_emulators, enable_bluestacks_adb
from base_frame import BASE_H, BASE_W
from base_layout import BaseEmuWindow
from emu_source import EmulatorSource, device_text
from hotkey import Hotkey, HotkeyTaken, MissedKeyWatch, handle_capture_key, hotkey_ok, hotkey_text
from hub_link import (TOOL_SIZE, VERSION, EmbeddedRoot, TapRight, other_tool, remember_topmost, single_instance,
                      topmost_before)
from numfmt import NO_DATA, grouped
from steam_window import auto_size, check_admin as check_steam_admin

import error_reports
from explore_bot import ExploreBot
import i18n
import laby
import message_box as messagebox
import report
import history_ui
import run_records
from run_log import LogView
from run_waits import MIN_CONTENT_W
import usage_stats
from i18n import t
from laby import (DATA, LOGS, MIN_SHARP_W, GameWindow, LabyrinthBot,
                  Recorder, Settings, delete_history, read_history, restore_history)
from laby_ui_style import (ADV_FIELD_W, BTN_GAP, CARD_GAP, CARD_PAD, FIELD_GAP, INFO_GAP, LINK_GAP, PALETTES, THEME_ICON, TITLE_GAP,
                           CollapsibleSection, IconBar, Skin, Tip, apply_base_styles, dark_title_bar,
                           flash_taskbar, info_button, on_screen, play_sound, show_value, slide_switch)
from ui_style import (COL_GAP, FONT_BODY, FONT_VALUE, INSET, MARGIN, PANE_PAD, TILE_PAD, attention, color_dropdown,
                      apply_settings_control_height, show_help, theme_transition)

APP_TITLE = 'Auto Labyrinth'
FONT = 'Segoe UI'
LOG_COLORS = {'time': 'muted', 'info': 'fg', 'win': 'accent', 'warn': 'warn', 'error': 'bad', 'done': 'ok'}
STATUS = {'idle': 'muted', 'ready': 'ok', 'running': 'ok', 'recording': 'accent', 'stopping': 'warn', 'done': 'ok',
          'stopped': 'warn', 'failed': 'bad', 'pausing': 'warn', 'paused': 'warn', 'waiting': 'warn'}
BUSY = ('running', 'recording', 'stopping')
HUB_PENDING = object()
HISTORY_COLUMNS = [('started', 'col_started', 112), ('minutes', 'col_min', 56), ('battles', 'col_battles', 56),
                   ('morale', 'col_morale', 52), ('outcome', 'col_outcome', 70)]


def duration(seconds):
    seconds = int(max(0, seconds))
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f'{h}:{m:02d}:{s:02d}' if h else f'{m}:{s:02d}'


def needs_resize(cw, ch):
    return ch <= 0 or cw < MIN_SHARP_W or abs(cw / ch - 16 / 9) > 0.01


def emu_window_class():
    return getattr(laby, 'EmuWindow', BaseEmuWindow)


class App:
    def __init__(self, root):
        self.root = root
        self.hub = root if isinstance(root, EmbeddedRoot) else None
        self.closing = False
        self.syncing_pin = False
        self.hotkey_handle = None
        self.missed_key_watch = None
        self.capturing_hotkey = False
        self.window_status = ('missing', None)
        self._action_state = None
        self.cfg = Settings.load()
        if self.hub:
            self.hub.blocked = HUB_PENDING
            self.cfg.theme = self.hub.theme
            self.cfg.language = self.hub.language or self.cfg.language
            if self.hub.sound is not None:
                self.cfg.sound = self.hub.sound
            if self.hub.pin_game is not None:
                self.cfg.pin_game = self.hub.pin_game
            self.hub.on_theme = self.set_theme
            self.hub.on_language = self.set_language
            self.hub.on_sound = lambda value: self.set_pref('sound', value, from_hub=True)
            self.hub.on_pin_game = self.sync_pin_game
        if self.cfg.theme not in PALETTES:
            self.cfg.theme = 'light'
        i18n.set_language(self.cfg.language)
        self.cfg.language = i18n.get_language()
        self._texts = []
        self._lockable = []
        self._hints = []
        self._pinned = set()
        self._called = False
        self.bot = None
        self.rec = None
        self.state = 'idle'
        self.elapsed = 0.0
        self.tracker = None
        self.history_reasons = {}
        self._showing_hint = False
        self._copied_job = None
        self.msgs = queue.Queue()
        self.steam_window = GameWindow()
        root.title(APP_TITLE)
        root.resizable(False, False)
        if on_screen(self.cfg.app_pos):
            root.geometry(f'+{self.cfg.app_pos[0]}+{self.cfg.app_pos[1]}')
        self.style = ttk.Style(root)
        self.skin = Skin(root, self.style)
        messagebox.setup(root, lambda: (self.skin.colors, i18n.get_language()))
        self._min_size = tuple(self.skin.px(n) for n in TOOL_SIZE)
        self.style.theme_use('clam')
        self.skin.apply(PALETTES[self.cfg.theme])

        px = self.skin.px
        main = ttk.Frame(root, padding=self.skin.pad(MARGIN))
        main.pack(fill='both', expand=True)
        header = ttk.Frame(main)
        header.pack(fill='x', pady=(0, px(CARD_GAP)))
        self.status_label = ttk.Label(header, text='', style='muted.Pill.TLabel')
        self.status_label.pack(side='left')
        self.build_toolbar(header)

        body = ttk.Frame(main)
        body.pack(fill='both', expand=True)
        left = ttk.Frame(body)
        left.grid(row=0, column=0, sticky='nsew')
        right = ttk.Frame(body)
        right.grid(row=0, column=1, sticky='nsew', padx=(self.skin.px(COL_GAP), 0))
        body.columnconfigure(0, minsize=self.skin.px(292))
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        self.emu = EmulatorSource(
            root=self.root, skin=self.skin, steam_window=self.steam_window,
            base=(BASE_W, BASE_H), t=t, tr=self._tr, get_lang=i18n.get_language,
            palette=self.palette, is_bot=lambda: self.state in BUSY,
            is_pinned=lambda: self.cfg.pin_game, pinned_hwnds=self._pinned,
            pin_game=lambda on: self.pin_game(on), fit_window=self.fit_window,
            log=lambda msg, level='info': self.write(msg, level),
            save_settings=lambda: self.save_settings(quiet=True),
            on_title=self.show_title, on_steam_status=self.show_steam_status,
            lock_on_search=lambda: (self.start_btn,),
            settings_widgets=self._lockable, hints=self._hints,
            saved_source=getattr(self.cfg, 'source', None), adb_serial=getattr(self.cfg, 'adb_serial', '') or '',
            emulator_choice=getattr(self.cfg, 'emulator_choice', None) or (),
            adb_cls=emu_window_class, detect_fn=lambda: detect_emulators(),
            enable_adb_fn=lambda: enable_bluestacks_adb(),
            ask_fn=lambda title, msg: messagebox.askokcancel(title, msg, parent=self.root),
            err_fn=lambda title, msg: messagebox.showerror(title, msg, parent=self.root))
        head, sec = self.section(left, 'sec_game')
        self.emu.build_game_card(sec, status_header=head)
        self.source_var, self.win_label, self.find_btn = self.emu.source_var, self.emu.win_label, self.emu.find_btn
        self.device_box, self.adb_var = self.emu.device_box, self.emu.adb_var

        head, sec = self.section(left, 'sec_explore')
        self.help_button(head, 'title_explore_help', 'msg_explore_help')
        self._tr(ttk.Label(head, style='Wip.TLabel'), 'wip_label').pack(side='left', padx=(px(8), 0))
        self._tr(ttk.Label(sec, style='Card.TLabel', wraplength=self.skin.px(255), justify='left'),
                 'route_scope').pack(anchor='w', pady=(0, px(4)))
        track = self.skin.segments(sec)
        track.pack(fill='x', pady=(0, px(FIELD_GAP)))
        track.columnconfigure((0, 1), weight=1, uniform='mode')
        self.mode_var = tk.StringVar(value=self.cfg.mode)
        for col, (value, key) in enumerate((('route', 'mode_route'), ('explore', 'mode_explore'))):
            seg = self._tr(ttk.Radiobutton(track, variable=self.mode_var, value=value, style='Seg.TRadiobutton',
                                           command=self.change_mode), key)
            seg.grid(row=0, column=col, sticky='ew')
            self._lockable.append((seg, 'normal'))
        grid = ttk.Frame(sec, style='CardInner.TFrame')
        grid.pack(fill='x')
        self.timeout_var, self.timeout_entry = self.number_row(grid, 'lbl_timeout',
                                                               f'{self.cfg.battle_timeout_min:g}', 0, decimal=True)
        self.build_camp_row(grid)

        head, sec = self.section(left, 'sec_options')
        self.options_help_btn = self.help_button(head, 'sec_options', 'msg_options_help')
        self.add_switch(sec, 'opt_tracker', 'tracker', lock=False)
        self.add_check(sec, 'opt_tap_delay', 'tap_delay')
        self.add_check(sec, 'opt_tap_offset', 'tap_offset')

        self.advanced = CollapsibleSection(left, self.skin, on_toggle=lambda _: self.fit_window())
        self._tr(self.advanced.label, 'adv_title')
        adv = self.advanced.body
        self.steam_adv, self.emu_adv, self.emu_restore = self.emu.build_adv_frames(adv)
        self.restore_var = self.add_check(self.steam_adv, 'auto_restore', 'auto_restore')
        self.add_check(self.emu_restore, 'auto_restore', 'auto_restore', var=self.restore_var)
        row = ttk.Frame(adv, style='CardInner.TFrame')
        row.pack(fill='x', pady=(self.skin.px(4), 0))
        row.columnconfigure(0, weight=1)
        row.columnconfigure(1, minsize=self.skin.px(ADV_FIELD_W))
        self._tr(ttk.Label(row, style='Card.TLabel'), 'opt_hotkey').grid(
            row=0, column=0, sticky='w', padx=(0, self.skin.px(BTN_GAP)))
        if not hotkey_ok(self.cfg.stop_hotkey):
            self.cfg.stop_hotkey = 'f10'
        self.hotkey_btn = ttk.Button(row, text=hotkey_text(self.cfg.stop_hotkey), width=14,
                                     command=self.capture_hotkey, style='Card.TButton')
        self.hotkey_btn.grid(row=0, column=1, sticky='ew')
        self.hotkey_btn.bind('<KeyPress>', self.on_hotkey_key)
        self.hotkey_btn.bind('<FocusOut>', lambda e: self.end_hotkey_capture())
        self._lockable.append((self.hotkey_btn, 'normal'))

        bottom = ttk.Frame(left)
        bottom.pack(side='bottom', fill='x', pady=(px(4), 0))
        reason_slot = ttk.Frame(bottom, height=self.skin.px(36))
        reason_slot.pack(fill='x')
        reason_slot.pack_propagate(False)
        self.action_reason = ttk.Label(reason_slot, style='Muted.TLabel', wraplength=self.skin.px(264), justify='left')
        self.action_reason.pack(anchor='sw')
        row = ttk.Frame(bottom)
        row.pack(fill='x')
        row.columnconfigure(0, weight=1, uniform='buttons')
        row.columnconfigure(1, weight=1, uniform='buttons')
        self.start_btn = self._tr(ttk.Button(row, command=self.start, style='Big.Accent.TButton'), 'btn_start')
        self.stop_btn = ttk.Button(row, command=self.stop, style='Big.Danger.TButton', state='disabled')
        self.pause_btn = ttk.Button(row, style='Big.TButton', state='disabled', command=self.toggle_pause)
        self.show_actions()

        cards = ttk.Frame(right)
        cards.pack(fill='x')
        self.card_values = {}
        for i, key in enumerate(('battles', 'morale', 'time')):
            card = ttk.Frame(cards, style='Card.TFrame', padding=self.skin.pad(TILE_PAD))
            card.grid(row=0, column=i, sticky='nsew', padx=(0 if i == 0 else px(CARD_GAP), 0))
            cards.columnconfigure(i, weight=1, uniform='card')
            self._tr(ttk.Label(card, style='CardTitle.TLabel'), 'card_' + key).pack(anchor='w')
            self.card_values[key] = ttk.Label(card)
            show_value(self.card_values[key], NO_DATA)
            self.card_values[key].pack(anchor='w')
        self.progress = ttk.Progressbar(right, mode='determinate', maximum=1.0, style='Run.Horizontal.TProgressbar')
        self.progress.pack(fill='x', pady=(px(CARD_GAP), 0))
        self.progress_label = ttk.Label(right, style='Muted.TLabel', wraplength=300, justify='left')
        right.bind('<Configure>', lambda e: self.progress_label.config(wraplength=max(200, e.width - px(INSET))))
        self.progress_label.pack(anchor='w', padx=(px(INSET), 0))

        self.tabs = ttk.Notebook(right)
        self.tabs.pack(fill='both', expand=True, pady=(px(CARD_GAP), 0))
        tab = self.skin.pane(self.tabs)
        self.tabs.add(tab)
        log_bottom = ttk.Frame(tab, style='Log.TFrame', padding=self.skin.pad((INSET - PANE_PAD, 8, INSET - PANE_PAD, 4)))
        log_bottom.pack(side='bottom', fill='x')
        ttk.Frame(tab, style='PaneLine.TFrame', height=1).pack(side='bottom', fill='x')
        self.log_copied_label = ttk.Label(log_bottom, style='Log.Muted.TLabel')
        self.log_copied_label.pack(side='left')
        log_actions = ttk.Frame(log_bottom, style='Log.TFrame')
        log_actions.pack(side='right')
        self.clear_log_btn = self._tr(ttk.Button(log_actions, command=self.clear_log, style='Ghost.Log.TButton'), 'btn_clear_log')
        self.clear_log_btn.pack(side='left', padx=(0, px(8)))
        self.copy_log_btn = self._tr(ttk.Button(log_actions, command=self.copy_log, style='Log.TButton'), 'btn_copy_log')
        self.copy_log_btn.pack(side='left')
        self.log_box = tk.Text(tab, height=12, width=48, state='disabled', font=self.skin.font(FONT_BODY), relief='flat',
                               borderwidth=0, highlightthickness=0, wrap='word', padx=px(INSET - PANE_PAD), pady=px(1), spacing1=1)
        scroll = ttk.Scrollbar(tab, orient='vertical', command=self.log_box.yview)
        self.log_box.config(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.log_box.pack(side='left', fill='both', expand=True)
        self.log_view = LogView(self.log_box, LOG_COLORS)
        tab = self.skin.pane(self.tabs)
        self.tabs.add(tab)
        history_ui.build_footer(self, tab, open_data_cmd=self.open_data_folder)
        self.history_totals = ttk.Label(tab, text='', style='Log.Muted.TLabel',
                                        padding=self.skin.pad((INSET - PANE_PAD, 1, INSET - PANE_PAD, 4)))
        self.history_totals.pack(side='top', fill='x')
        self.history = ttk.Treeview(tab, columns=[c for c, _, _ in HISTORY_COLUMNS], show='headings', height=9,
                                    selectmode='extended')
        for name, _, width in HISTORY_COLUMNS:
            width = px(width)
            self.history.column(name, width=width, minwidth=width, anchor='w' if name in ('started', 'outcome')
                                else 'e', stretch=name == 'started')
        self.history_scroll = ttk.Scrollbar(tab, orient='vertical', command=self.history.yview)
        self.history.config(yscrollcommand=self.history_scroll.set)
        self.history_scroll.pack(side='right', fill='y')
        self.history.pack(side='left', fill='both', expand=True, padx=(px(INSET - PANE_PAD), 0))
        history_ui.bind_tree(self)
        self.history_empty = self._tr(ttk.Label(tab, style='Empty.TLabel'), 'hist_empty')

        self.apply_theme()
        self.retranslate()
        self.update_camp_row()
        self.emu.show_source()
        if self.hub:
            self.paint_window_status()
            root.after(50, self.wait_for_hub)
        else:
            self.find_game()
        self.load_history()
        self.render()
        self.write(t('hint'), 'info', stamp=False)
        self._showing_hint = True
        self.setup_hotkey(self.cfg.stop_hotkey)
        self.render()
        self.advanced.toggle()
        self.advanced.toggle()
        if self.hub:
            self.hub.report(sound=bool(self.cfg.sound), pin_game=bool(self.cfg.pin_game))
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.after(100, self.pump)
        root.after(2000, self.watch_window)

    def build_toolbar(self, parent):
        self.bar = IconBar(parent, self.skin, {'sound': lambda: self.set_pref('sound', not self.cfg.sound),
                                              'pin': lambda: self.set_pref('pin_game', not self.cfg.pin_game),
                                              'size': self.show_tracker, 'theme': self.toggle_theme},
                           dict.fromkeys(IconBar.ORDER, ''), lang=i18n.get_language, report=self.open_report)
        self.bar.frame.pack(side='right')
        for button in self.bar.buttons.values():
            button.configure(takefocus=True)
        lang_row = ttk.Frame(parent)
        if not self.hub:
            lang_row.pack(side='right', padx=(0, self.skin.px(LINK_GAP)))
        self.lang_box = ttk.Combobox(lang_row, state='readonly', width=11, values=list(i18n.LANGUAGES.values()),
                                     style='TCombobox')
        self.lang_box.current(list(i18n.LANGUAGES).index(self.cfg.language))
        self.lang_box.bind('<<ComboboxSelected>>', lambda e: self.change_language())
        self.lang_box.pack(side='left')

    def _tr(self, widget, key, **kw):
        self._texts.append((widget, key, kw))
        widget.config(text=t(key, **kw))
        return widget

    def section(self, parent, key):
        frame = ttk.Frame(parent, style='Card.TFrame', padding=self.skin.pad(CARD_PAD))
        frame.pack(fill='x', pady=(0, self.skin.px(CARD_GAP)))
        head = ttk.Frame(frame, style='CardInner.TFrame')
        head.pack(fill='x')
        self._tr(ttk.Label(head, style='Section.TLabel'), key).pack(side='left')
        content = ttk.Frame(frame, style='CardInner.TFrame')
        content.pack(fill='x', pady=(self.skin.px(TITLE_GAP), 0))
        return head, content

    def help_button(self, head, title, message):
        button = info_button(head, self.skin, lambda: show_help(self.root, self.skin.colors, t(title), t(message),
                                                                i18n.get_language()), i18n.get_language)
        button.pack(side='left', padx=(self.skin.px(INFO_GAP), 0))
        return button

    def build_camp_row(self, parent):
        toggle = ttk.Frame(parent, style='CardInner.TFrame')
        toggle.grid(row=1, column=0, sticky='w', padx=(0, self.skin.px(BTN_GAP)), pady=(self.skin.px(FIELD_GAP), 0))
        self.camp_var = self.add_switch(toggle, 'opt_camp', 'camp', command=self.update_camp_row)
        self.camp_morale_var, self.camp_entry = self.number_row(parent, None, self.cfg.camp_morale, 1, signed=True)

    def number_row(self, parent, key, value, row, decimal=False, signed=False):
        pady = (self.skin.px(FIELD_GAP) if row > 0 else 0, 0)
        if key is not None:
            if parent.grid_size() == (0, 0):
                parent.columnconfigure(0, weight=1)
            self._tr(ttk.Label(parent, style='Card.TLabel'), key).grid(row=row, column=0, sticky='w',
                                                                       padx=(0, self.skin.px(BTN_GAP)), pady=pady)
        var = tk.StringVar(value=str(value))
        pattern = r'\d*([.,]\d*)?' if decimal else r'-?\d*' if signed else r'\d*'
        entry = ttk.Entry(parent, textvariable=var, width=7, justify='right', validate='key',
                          validatecommand=(parent.register(lambda text: re.fullmatch(pattern, text) is not None), '%P'))
        entry.grid(row=row, column=1, sticky='e', pady=pady)
        var.trace_add('write', lambda *a: entry.config(style='TEntry'))
        self._lockable.append((entry, 'normal'))
        return var, entry

    def add_check(self, parent, key, attr, pady=0, var=None):
        if var is None:
            var = tk.BooleanVar(value=bool(getattr(self.cfg, attr)))
        check = self._tr(ttk.Checkbutton(parent, variable=var, style='TCheckbutton'), key)
        check.pack(anchor='w', pady=(pady, 0))

        def changed(*_):
            setattr(self.cfg, attr, bool(var.get()))
            self.save_settings(quiet=True)
        var.trace_add('write', changed)
        self._lockable.append((check, 'normal'))
        return var

    def add_switch(self, parent, key, attr, lock=True, command=None, pady=0, **kw):
        var = tk.BooleanVar(value=bool(getattr(self.cfg, attr)))
        check = self._tr(ttk.Checkbutton(parent, variable=var, style='Switch.TCheckbutton'), key, **kw)
        check.pack(anchor='w', pady=(pady, 0))

        def changed(*_):
            setattr(self.cfg, attr, bool(var.get()))
            slide_switch(check, bool(var.get()))
            if command:
                command()
            self.save_settings(quiet=True)
        var.trace_add('write', changed)
        if lock:
            self._lockable.append((check, 'normal'))
        return var

    def update_camp_row(self):
        busy = self.state in BUSY
        self.camp_entry.config(state='normal' if self.camp_var.get() and not busy else 'disabled')

    def change_language(self):
        self.lang_box.selection_clear()
        self.cfg.language = list(i18n.LANGUAGES)[self.lang_box.current()]
        i18n.set_language(self.cfg.language)
        self.retranslate()
        self.save_settings(quiet=True)
        if self.hub:
            self.hub.report(language=self.cfg.language)

    def set_language(self, code):
        if code in i18n.LANGUAGES and code != self.cfg.language:
            self.lang_box.current(list(i18n.LANGUAGES).index(code))
            self.change_language()

    def retranslate(self):
        for widget, key, kw in self._texts:
            widget.config(text=t(key, **kw))
        if self.capturing_hotkey:
            self.hotkey_btn.config(text=t('hotkey_press'))
        self.show_title()
        self.tabs.tab(0, text=t('tab_log'))
        self.tabs.tab(1, text=t('tab_history'))
        for name, key, _ in HISTORY_COLUMNS:
            self.history.heading(name, text=t(key), anchor='w' if name in ('started', 'outcome') else 'e')
        self.paint_window_status()
        self.load_history()
        if self._showing_hint:
            self.clear_log()
            self.write(t('hint'), 'info', stamp=False)
            self._showing_hint = True
        if self._copied_job is not None:
            self.log_copied_label.config(text=t('log_copied'))
        self.render()

    def toggle_theme(self):
        if self.hub and self.hub.request_theme_toggle():
            return
        new_theme = 'dark' if self.cfg.theme == 'light' else 'light'
        if self.hub:
            self.set_theme(new_theme)
        else:
            theme_transition(self.root, lambda: self.set_theme(new_theme))

    def set_theme(self, theme):
        if theme in PALETTES and theme != self.cfg.theme:
            self.cfg.theme = theme
            self.apply_theme()
            self.save_settings(quiet=True)
            if self.hub:
                self.hub.report(theme=theme)

    def palette(self):
        return PALETTES[self.cfg.theme]

    def apply_theme(self):
        c = self.palette()
        s = self.style
        s.theme_use('clam')
        self.skin.apply(c)
        apply_base_styles(s, c, FONT)
        apply_settings_control_height(s, self.skin.px)
        font = self.skin.font
        s.configure('Muted.TLabel', foreground=c['muted'])
        s.configure('Wip.TLabel', background=c['card'], foreground=c['warn'], font=font(FONT_BODY))
        s.configure('Help.TLabel', background=c['card'], foreground=c['accent'], font=font(FONT_BODY + ('underline',)))
        s.configure('CardTitle.TLabel', background=c['card'], foreground=c['muted'], font=font(FONT_BODY))
        s.configure('CardValue.TLabel', background=c['card'], foreground=c['fg'], font=font(FONT_VALUE))
        s.map('TEntry', foreground=[('disabled', c['muted'])])
        s.configure('TCheckbutton', background=c['card'], foreground=c['fg'], padding=self.skin.tight((0, 2)))
        s.map('TCheckbutton', background=[('active', c['card'])], foreground=[('disabled', c['disabled'])])
        s.configure('TCombobox', background=c['bg'], foreground=c['fg'])
        s.map('TCombobox', foreground=[('readonly', c['fg'])], selectbackground=[('readonly', c['panel'])],
              selectforeground=[('readonly', c['fg'])])
        s.configure('TNotebook.Tab', background=c['bg'], foreground=c['muted'], padding=self.skin.tight((12, 3, 12, 5)))
        s.configure('Run.Horizontal.TProgressbar', background=c['bg'], troughcolor=c['hover'], bordercolor=c['hover'],
                    thickness=self.skin.tight(6))
        s.map('TNotebook.Tab', foreground=[('selected', c['fg']), ('active', c['fg'])],
              padding=[('selected', s.lookup('TNotebook.Tab', 'padding'))])
        s.configure('Treeview', background=c['panel'], fieldbackground=c['panel'], foreground=c['fg'],
                    bordercolor=c['panel'], lightcolor=c['panel'], darkcolor=c['panel'], rowheight=self.skin.px(20))
        s.map('Treeview', background=[('selected', c['accent'])], foreground=[('selected', c['accent_fg'])])
        s.configure('Treeview.Heading', background=c['panel'], foreground=c['muted'], bordercolor=c['card_line'],
                    lightcolor=c['panel'], darkcolor=c['panel'], relief='flat', font=font(FONT_BODY))
        s.map('Treeview.Heading', background=[('active', c['hover'])])
        s.configure('Empty.TLabel', background=c['panel'], foreground=c['muted'])
        s.configure('TScrollbar', background=c['panel'], troughcolor=c['panel'], bordercolor=c['panel'],
                    lightcolor=c['panel'], darkcolor=c['panel'])
        self.root.configure(bg=c['bg'])
        self.log_box.config(bg=c['panel'], fg=c['fg'], insertbackground=c['fg'],
                            selectbackground=c['accent'], selectforeground=c['accent_fg'])
        for tag, key in LOG_COLORS.items():
            self.log_box.tag_configure(tag, foreground=c[key])
        for box in (self.lang_box, self.device_box):
            color_dropdown(box, c)
        self.advanced.show()
        self.render_bar()
        self.paint_window_status()
        dark = self.cfg.theme == 'dark'
        if not self.hub:
            dark_title_bar(self.root, dark)
        if self.tracker:
            self.tracker.configure(bg=c['bg'])
            dark_title_bar(self.tracker, dark)

    @property
    def window(self):
        return self.emu.window

    def emulator_mode(self):
        return self.emu.emulator_mode()

    def show_title(self):
        self.root.title(APP_TITLE + ' - ' + t('src_emulator' if self.emulator_mode() else 'src_steam'))

    def wait_for_hub(self):
        if self.closing:
            return
        if self.hub.blocked is HUB_PENDING:
            self.root.after(50, self.wait_for_hub)
        else:
            self.find_game()

    def find_game(self):
        if self.closing or self.state in BUSY:
            return
        if self.hub and self.hub.blocked is HUB_PENDING:
            self.paint_window_status()
            return
        self.emu.find_game(then=self.render)

    def find_window(self):
        if self.closing or self.state in BUSY:
            return False
        if self.hub and self.hub.blocked is HUB_PENDING:
            self.paint_window_status()
            return False
        found = self.emu.find_window()
        self.render()
        return found

    def emulator_status(self):
        if self.emu.searching or not self.emu.window_found:
            return 'missing', None
        return 'ready', tuple(self.emu.window_size)

    def show_steam_status(self):
        """EmulatorSource calls this after every Steam window search."""
        if not self.emu.window_found:
            self.window_status = ('missing', None)
        elif self.window.minimized():
            self.window_status = ('minimized', None)
        else:
            w, h = self.window.client_size()
            self.window_status = ('resize' if needs_resize(w, h) else 'ready', (w, h))
        self.paint_window_status()

    def paint_window_status(self):
        c = self.palette()
        status, size = self.window_status
        if self.hub and self.hub.blocked is HUB_PENDING:
            self.win_label.config(text=t('err_wait_hub'), foreground=c['warn'])
        elif self.emulator_mode():
            self.emu.show_emulator_status()
        elif status == 'missing':
            self.win_label.config(text=t('win_missing'), foreground=c['bad'])
        elif status == 'minimized':
            self.win_label.config(text=t('win_minimized'), foreground=c['warn'])
        else:
            w, h = size
            self.win_label.config(text=t('win_found', w=w, h=h), foreground=c['ok' if status == 'ready' else 'warn'])

    def watch_window(self):
        if self.state not in BUSY and not self.emulator_mode():
            self.find_window()
        self.root.after(2000, self.watch_window)

    def ensure_game_size(self):
        if self.window.minimized():
            self.window.restore_no_focus()
        cw, ch = self.window.client_size()
        if not needs_resize(cw, ch):
            return True
        w, h = auto_size(cw, MIN_SHARP_W)
        error = self.window.set_client_size(w, h, shrink=True)
        self.find_window()
        nw, nh = self.window.client_size()
        if not error:
            self.write(t('size_auto', cw=cw, ch=ch, w=nw, h=nh))
            return True
        reason = t(error, w=w, h=h, cw=nw, ch=nh)
        if error != 'err_need_admin' and self.window.content_width() >= MIN_CONTENT_W:
            self.write(t('size_auto_fail', reason=reason), 'warn')
            return True
        messagebox.showerror(t('title_error'), reason, parent=self.root)
        return False

    def apply_pin(self):
        if self.hub and (self.hub.blocked or (self.syncing_pin and self.state != 'running')):
            return
        if not self.window.alive() and not self.find_window():
            return
        if not self.pin_game(self.cfg.pin_game):
            self.write(t('pin_fail'), 'warn')

    def set_pref(self, name, value, from_hub=False):
        value = bool(value)
        if value == getattr(self.cfg, name):
            return
        setattr(self.cfg, name, value)
        if name == 'pin_game':
            self.syncing_pin = from_hub
            try:
                self.apply_pin()
            finally:
                self.syncing_pin = False
        self.save_settings(quiet=True)
        if self.hub and not from_hub:
            self.hub.report(**{name: value})
        self.render_bar()

    def sync_pin_game(self, value):
        self.set_pref('pin_game', value, from_hub=True)

    def pin_game(self, on):
        hwnd = self.window.hwnd
        if on:
            remember_topmost(hwnd, self.window.is_topmost())
            self._pinned.add(hwnd)
            return self.window.set_topmost(True)
        if hwnd not in self._pinned:
            return True
        self._pinned.discard(hwnd)
        before = topmost_before(hwnd)
        return True if before is None else self.window.set_topmost(before)

    def report_context(self):
        return {'tool': APP_TITLE, 'key': 'auto-labyrinth', 'version': VERSION, 'data': DATA,
                'run_details': self.report_run, 'details': self.report_details,
                'last_error': lambda: self.emu.hide_devices(_LAST_ERROR),
                'log_tail': lambda: self.emu.hide_devices(self.log_view.text()),
                'make_file': self.report_files, 'game_pictures': self.report_pictures,
                'list_runs': self.report_run_choices, 'for_run': self.report_ctx_for_run,
                'theme': lambda: self.cfg.theme,
                'busy': lambda: self.state in BUSY}

    def open_report(self, kind='bug', run_id=None):
        if kind not in ('bug', 'idea'):
            return None
        return report.open_report(self.root, kind, self.report_context(), self.skin.colors, i18n.get_language(), run_id=run_id)

    def report_run_choices(self, lang, include_id=None):
        return run_records.run_choices(self.report_runs(), lang, include_id=include_id)

    def report_ctx_for_run(self, run_id):
        ctx = self.report_context()
        ctx['run_details'] = lambda r=run_id: self.report_run(selected=r)
        ctx['make_file'] = lambda r=run_id: self.report_files(selected=r)
        ctx['game_pictures'] = lambda r=run_id: self.report_pictures(selected=r)
        return ctx

    def report_details(self):
        """Only already known state: never capture or search the game window again, and put no player data in the form."""
        status, size = self.window_status
        window = f'{size[0]}x{size[1]} ({status})' if size else status
        if self.emulator_mode():
            w = self.emu.emu_window
            client = f'Epic Seven (emulator: {w.emulator or "not connected"}, {device_text(w.serial)})'
        else:
            client = 'Epic Seven (Steam)'
        return [(label, self.emu.hide_devices(str(value))) for label, value in
                (('Game client', client), ('Game window', window), ('Run state', self.state))]

    def run_settings(self):
        cfg = dict(asdict(self.cfg), source=self.source_var.get())
        return report.settings_text(cfg, ('mode', 'source', 'camp', 'camp_morale', 'battle_timeout_min', 'tap_delay', 'tap_offset',
                                          'auto_restore', 'pin_game'),
                                    {'source': ('steam', 'emulator'), 'mode': laby.MODES}).replace(': ', '=').replace('\n', ', ')

    def report_runs(self):
        """May run on a separate thread: must not touch Tk."""
        return run_records.all_runs(LOGS, run_records.table_rows(read_history(limit=None)), self.state in BUSY)

    def report_run(self, selected=None):
        return [(label, self.emu.hide_devices(value))
                for label, value in run_records.stop_lines(self.report_runs(), VERSION, selected=selected)]

    def report_files(self, selected=None):
        return run_records.log_files(LOGS, self.report_runs(), selected=selected)

    def report_pictures(self, selected=None):
        return run_records.pictures(LOGS, self.report_runs(), selected=selected)

    def on_log(self, msg, level='info'):
        self.msgs.put(('log', msg, level))

    def on_update(self, bot):
        self.msgs.put(('update', None, None))

    def write(self, msg, level='info', stamp=True):
        if stamp:
            self._showing_hint = False
        self.log_view.add(msg, level, stamp=stamp)

    def copy_log(self):
        text = self.log_view.text()
        if not text:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.log_copied_label.config(text=t('log_copied'))
        if self._copied_job is not None:
            self.root.after_cancel(self._copied_job)
        self._copied_job = self.root.after(2000, self.clear_copied_feedback)

    def clear_copied_feedback(self):
        self._copied_job = None
        self.log_copied_label.config(text='')

    def clear_log(self):
        self._showing_hint = False
        self.log_view.clear()

    def pump(self):
        try:
            while True:
                kind, msg, level = self.msgs.get_nowait()
                if kind == 'log':
                    self.write(msg, level)
                elif kind == 'stop':
                    self.stop()
        except queue.Empty:
            pass
        if self.closing and not any(j and j.thread and j.thread.is_alive() for j in (self.bot, self.rec)):
            self.finish_close()
            return
        if self.rec is not None:
            if self.state in ('recording', 'stopping') and self.rec.thread and not self.rec.thread.is_alive():
                self.rec = None
                self.set_state('idle')
        elif self.state in ('running', 'stopping') and self.bot and self.bot.thread and not self.bot.thread.is_alive():
            self.finish(self.bot.outcome or 'failed')
        self.render()
        self.root.after(200, self.pump)

    def fit_window(self):
        self.root.update_idletasks()
        need = (self.root.winfo_reqwidth(), self.root.winfo_reqheight())
        self._min_size = tuple(max(a, b) for a, b in zip(self._min_size, need))
        self.root.minsize(*self._min_size)

    def show_actions(self):
        mode = 'record' if self.state == 'recording' or (self.state == 'stopping' and self.rec is not None) else (
            'bot' if self.state in BUSY else 'idle')
        if mode == self._action_state:
            return
        self._action_state = mode
        for btn in (self.start_btn, self.pause_btn, self.stop_btn):
            btn.grid_forget()
        if mode == 'bot':
            self.pause_btn.grid(row=0, column=0, sticky='ew')
            self.stop_btn.grid(row=0, column=1, sticky='ew', padx=(self.skin.px(BTN_GAP), 0))
        elif mode == 'record':
            self.stop_btn.grid(row=0, column=0, columnspan=2, sticky='ew')
        else:
            self.start_btn.grid(row=0, column=0, columnspan=2, sticky='ew')

    def action_status(self):
        if self.state in BUSY:
            return False, t('reason_rec') if self.rec is not None and self.state == 'recording' else ''
        blocked = self.hub.blocked if self.hub else None
        if blocked is HUB_PENDING:
            return False, t('reason_hub_pending')
        if blocked is not None:
            return False, t('reason_hub_busy', name=blocked)
        status, _ = self.window_status
        if status == 'missing':
            return False, ''
        if status == 'resize':
            return True, t('reason_size')
        if status == 'minimized':
            return True, t('reason_minimized')
        return True, ''

    def update_actions(self):
        busy = self.state in BUSY or self.closing
        allowed, reason = self.action_status()
        can_find = not busy and not (self.hub and self.hub.blocked is HUB_PENDING)
        launch_state = 'normal' if allowed and not busy else 'disabled'
        self.start_btn.configure(state=launch_state)
        self.find_btn.configure(state='normal' if can_find else 'disabled')
        self.stop_btn.configure(state='normal' if self.state in ('running', 'recording') else 'disabled')
        self.pause_btn.configure(state='normal' if self.state == 'running' else 'disabled')
        if allowed and not reason:
            reason = t('hint_open_labyrinth')
        self.action_reason.configure(text=reason)

    def render_bar(self):
        sound, pin = self.cfg.sound, self.cfg.pin_game
        allow_pin = not self.closing and not (self.hub and self.hub.blocked)
        self.bar.show('sound', 'bell' if sound else 'bell_off', on=sound,
                      tip=t('tip_sound_turn_off' if sound else 'tip_sound_turn_on'))
        self.bar.show('pin', 'pin' if pin else 'pin_off', on=pin, enabled=allow_pin,
                      tip=t('tip_unpin' if pin else 'tip_pin'))
        self.bar.show('size', 'shrink', enabled=self.state in ('running', 'stopping') and self.rec is None,
                      tip=t('tip_tracker'))
        self.bar.show('theme', THEME_ICON[self.cfg.theme],
                      tip=t('tip_to_light' if self.cfg.theme == 'dark' else 'tip_to_dark'))

    def set_state(self, state):
        self.state = state
        busy = state in BUSY
        self.show_actions()
        self.update_actions()
        if busy and self.capturing_hotkey:
            self.end_hotkey_capture()
        for widget, normal in self._lockable:
            widget.config(state='disabled' if busy else normal)
        self.update_camp_row()
        self.emu.update_device_box()
        if self.tracker:
            self.tr_stop.config(state=self.stop_btn.cget('state'))
            self.tr_pause.config(state=self.pause_btn.cget('state'))
        if hasattr(self, 'history_reason'):
            self.show_history_reason()

    def finish(self, outcome):
        self.set_state(outcome)
        self.hide_tracker()
        self.load_history()
        if self.cfg.sound and outcome in ('done', 'failed'):
            play_sound(outcome == 'done')
        if outcome in ('done', 'failed'):
            flash_taskbar(ctypes.windll.user32.GetAncestor(self.root.winfo_id(), 2))
        if outcome == 'failed':
            report.ask_after_error(self.root, self.report_context(), self.skin.colors, i18n.get_language(), 'Run failed')

    def render(self):
        bot = self.bot
        shown = self.state
        if self.emulator_mode():
            self.window_status = self.emulator_status()
        self.update_actions()
        self.render_bar()
        if shown == 'idle' and self.window_status[0] == 'ready' and self.action_status()[0]:
            shown = 'ready'
        if shown == 'running' and bot and bot.waiting:
            shown = 'waiting'
        elif shown == 'running' and bot and bot.pause_requested:
            shown = 'paused' if bot.paused else 'pausing'
        if shown == 'waiting' and not self._called:
            self._called = True
            win = self.tracker or self.root
            attention(ctypes.windll.user32.GetAncestor(win.winfo_id(), 2), sound=self.cfg.sound)
        elif shown != 'waiting':
            self._called = False
        label = t('st_' + shown)
        if self.hub:
            self.hub.report(status=[STATUS[shown], label],
                            busy=bool(self.bot and self.bot.thread and self.bot.thread.is_alive()))
        status = f'●  {label}'
        self.status_label.config(text=status, style=f'{STATUS[shown]}.Pill.TLabel')
        pausing = bool(bot and bot.pause_requested and self.state == 'running')
        self.pause_btn.config(text=t('btn_resume' if pausing else 'btn_pause'))
        stop_text = self.stop_text()
        self.stop_btn.configure(text=stop_text)
        if self.tracker:
            self.tr_stop.configure(text=stop_text)
            self.tr_pause.configure(image=self.skin.bar_image('play' if pausing else 'pause'))
            self.tr_pause_tip.text = t('tip_resume' if pausing else 'tip_pause')
            self.tr_expand_tip.text = t('tip_expand')
        if self.rec is not None and self.state in ('recording', 'stopping'):
            self.progress_label.configure(text=t('reason_rec') if self.state == 'recording' else '')
            self.progress.configure(value=0.0)
            return
        if not bot:
            self.progress.configure(value=0.0)
            return
        running = self.state in ('running', 'stopping')
        if running:
            self.elapsed = bot.elapsed()
        morale = NO_DATA if bot.morale is None else str(bot.morale)
        show_value(self.card_values['battles'], f'{bot.battles:,}')
        show_value(self.card_values['morale'], morale)
        show_value(self.card_values['time'], duration(self.elapsed))
        if running:
            text, share = bot.progress()
            self.progress_label.config(text=text)
            self.progress.configure(value=share)
        else:
            marker = t('image', path='').rstrip()
            self.progress_label.config(text=(bot.result or '').split(marker)[0])
            self.progress.configure(value=1.0 if self.state == 'done' else 0.0)
        if self.tracker:
            self.tr_status.config(text=status, style=f'{STATUS[shown]}.Pill.TLabel')
            self.tr_battles.config(text=f'{t("card_battles")} {bot.battles:,}')
            self.tr_morale.config(text=f'{t("card_morale")} {morale}')
            self.tr_time.config(text=duration(self.elapsed))

    def setup_hotkey(self, name):
        try:
            handle = Hotkey(name, lambda: self.msgs.put(('stop', None, None)))
            if self.hotkey_handle is not None:
                self.hotkey_handle.remove()
            self.hotkey_handle = handle
            return True
        except (OSError, ValueError) as e:
            self.write(t('err_hotkey', key=hotkey_text(name), err=t('hotkey_taken') if isinstance(e, HotkeyTaken) else e), 'warn')
            return False

    def stop_text(self):
        return t('btn_stop', hotkey=hotkey_text(self.cfg.stop_hotkey)) if self.hotkey_handle else t('btn_stop_only')

    def capture_hotkey(self):
        if self.capturing_hotkey:
            return
        self.capturing_hotkey = True
        self.hotkey_btn.config(text=t('hotkey_press'))
        self.hotkey_btn.focus_set()
        self.missed_key_watch = MissedKeyWatch(self.hotkey_btn, self.pick_hotkey)

    def end_hotkey_capture(self):
        self.capturing_hotkey = False
        if self.missed_key_watch is not None:
            self.missed_key_watch.stop()
            self.missed_key_watch = None
        self.hotkey_btn.config(text=hotkey_text(self.cfg.stop_hotkey))

    def on_hotkey_key(self, event):
        return handle_capture_key(self, event)

    def pick_hotkey(self, name):
        if not name:
            self.write(t('hotkey_unsupported'), 'warn')
        elif not hotkey_ok(name):
            self.write(t('hotkey_bad', hotkey=hotkey_text(name)), 'warn')
        elif (name != self.cfg.stop_hotkey or self.hotkey_handle is None) and self.setup_hotkey(name):
            self.cfg.stop_hotkey = name
            self.save_settings(quiet=True)
            self.stop_btn.configure(text=self.stop_text())
            if self.tracker:
                self.tr_stop.configure(text=self.stop_text())
            self.write(t('hotkey_set', hotkey=hotkey_text(name)))
        self.end_hotkey_capture()

    def show_tracker(self):
        if self.tracker or self.state not in ('running', 'stopping'):
            return
        self.cfg.app_pos = [self.root.winfo_x(), self.root.winfo_y()]
        tr = tk.Toplevel(self.root)
        tr.title(APP_TITLE)
        px = self.skin.px
        tr.resizable(False, False)
        tr.attributes('-topmost', True)
        frame = ttk.Frame(tr, padding=(px(INSET), px(8)))
        frame.pack(fill='both', expand=True)
        self.tr_status = ttk.Label(frame, text='', style='muted.Pill.TLabel')
        self.tr_status.pack(side='left', padx=(0, px(BTN_GAP)))
        self.tr_battles = ttk.Label(frame, text='')
        self.tr_battles.pack(side='left', padx=(0, px(BTN_GAP)))
        self.tr_morale = ttk.Label(frame, text='', style='Muted.TLabel')
        self.tr_morale.pack(side='left', padx=(0, px(BTN_GAP)))
        self.tr_time = ttk.Label(frame, text='', style='Muted.TLabel')
        self.tr_time.pack(side='left', padx=(0, px(BTN_GAP)))
        expand = ttk.Button(frame, image=self.skin.bar_image('expand'), style='Icon.TButton', command=self.hide_tracker)
        expand.pack(side='right', fill='y')
        self.tr_expand_tip = Tip(expand, t('tip_expand'))
        stop_text = self.stop_text()
        self.tr_stop = ttk.Button(frame, text=stop_text, command=self.stop,
                                  style='Danger.TButton', state=self.stop_btn.cget('state'))
        self.tr_stop.pack(side='right', padx=(0, px(BTN_GAP)))
        self.tr_pause = ttk.Button(frame, image=self.skin.bar_image('pause'), style='Icon.TButton',
                                    command=self.toggle_pause, state=self.pause_btn.cget('state'))
        self.tr_pause.pack(side='right', fill='y', padx=(0, px(BTN_GAP)))
        self.tr_pause_tip = Tip(self.tr_pause, t('tip_pause'))
        tr.protocol('WM_DELETE_WINDOW', self.hide_tracker)
        pos = self.cfg.tracker_pos if on_screen(self.cfg.tracker_pos) else self.cfg.app_pos
        if on_screen(pos):
            tr.geometry(f'+{pos[0]}+{pos[1]}')
        tr.configure(bg=self.palette()['bg'])
        self.tracker = tr
        dark_title_bar(tr, self.cfg.theme == 'dark')
        self.root.withdraw()
        self.render()

    def hide_tracker(self):
        if not self.tracker:
            return
        self.cfg.tracker_pos = [self.tracker.winfo_x(), self.tracker.winfo_y()]
        self.tracker.destroy()
        self.tracker = None
        self.root.deiconify()
        self.root.lift()

    def load_history(self):
        self.history.delete(*self.history.get_children())
        self.history_reasons = {}
        self.history_rows = {}
        self.history_run_ids = {}
        rows = read_history(limit=None)
        self.history_total_runs = len(rows)
        for row in rows[:200]:
            outcome = row.get('outcome', '')
            iid = self.history.insert('', 'end', values=(
                row.get('started', '')[:16], row.get('minutes', ''), grouped(row.get('battles', '')),
                row.get('morale', ''), t('out_' + outcome) if outcome in ('done', 'stopped', 'failed') else outcome))
            self.history_reasons[iid] = row.get('result', '')
            self.history_rows[iid] = row
            self.history_run_ids[iid] = row.get('started', '')

        def total(key):
            return sum(int(r.get(key) or 0) for r in rows if (r.get(key) or '0').isdigit())
        if rows:
            self.history_totals.config(text=t('hist_totals', runs=len(rows), battles=total('battles')))
            self.history_totals.pack(side='top', fill='x', before=self.history_scroll)
            self.history_empty.place_forget()
        else:
            self.history_totals.config(text='')
            self.history_totals.pack_forget()
            self.history_empty.place(in_=self.history, relx=.5, rely=.5, anchor='center')
        self.show_history_reason()

    def history_busy(self):
        return self.state in BUSY

    def update_history_buttons(self):
        history_ui.update_buttons(self, self.history_busy(), t)

    def on_history_select(self):
        history_ui.on_select(self)

    def forget_history_undo(self):
        history_ui.forget_undo(self)

    def show_history_reason(self):
        history_ui.show_reason_with_undo(self, self.history_busy(), t('hist_pick'), t)

    def history_menu(self, event):
        return history_ui.show_menu_with_delete(self, event, self.history_busy(), t)

    def ask_delete_all(self):
        return history_ui.confirm_delete_all(self, self.history_total_runs, t)

    def delete_selected_history(self):
        selected = self.history.selection()
        if self.history_busy() or not selected:
            return
        self.delete_history_rows([self.history_rows[iid] for iid in selected if iid in self.history_rows], undo=True)

    def delete_all_history(self):
        if self.history_busy() or not self.history_rows or not self.ask_delete_all():
            return
        self.delete_history_rows(read_history(limit=None), undo=True)

    def delete_history_rows(self, rows, undo=True):
        history_ui.delete_rows(self, rows, busy=self.history_busy(), delete_fn=delete_history,
                               reload_fn=self.load_history, translate=t, undo=undo)

    def undo_history_delete(self):
        history_ui.undo_delete(self, busy=self.history_busy(), restore_fn=restore_history,
                               reload_fn=self.load_history, translate=t)

    def report_selected_history(self):
        selected = self.history.selection()
        if len(selected) != 1:
            return
        run_id = run_records.find_run_id(self.report_runs(), self.history_run_ids.get(selected[0]))
        self.open_report('bug', run_id=run_id)

    def open_data_folder(self):
        os.makedirs(DATA, exist_ok=True)
        try:
            os.startfile(DATA)
        except OSError as e:
            self.write(t('err_open_data', e=e), 'warn')

    @staticmethod
    def read_number(var, low, allow_empty=False, high=None):
        text = var.get().strip().replace(',', '.')
        if allow_empty and not text:
            return 0
        try:
            value = float(text)
        except ValueError:
            return None
        return value if value >= low and (high is None or value <= high) else None

    def change_mode(self):
        self.save_settings(quiet=True)

    def save_settings(self, quiet=False):
        checks = ((self.timeout_var, self.timeout_entry, 1, None, 'battle_timeout_min', float),
                  (self.camp_morale_var, self.camp_entry, -50, 50, 'camp_morale', int))
        ok = True
        for var, entry, low, high, attr, cast in checks:
            value = self.read_number(var, low, high=high)
            if value is None:
                if not quiet and not (attr == 'camp_morale' and not self.cfg.camp):
                    entry.config(style='Bad.TEntry')
                    ok = False
                continue
            setattr(self.cfg, attr, cast(value))
        if not ok:
            return False
        self.cfg.mode = self.mode_var.get()
        self.cfg.source = self.source_var.get()
        self.cfg.adb_serial = self.adb_var.get().strip()
        self.cfg.emulator_choice = list(self.emu.emulator_choice)
        if self.tracker:
            self.cfg.tracker_pos = [self.tracker.winfo_x(), self.tracker.winfo_y()]
        elif self.root.winfo_viewable():
            self.cfg.app_pos = [self.root.winfo_x(), self.root.winfo_y()]
        self.cfg.save()
        return True

    def hub_allows_game_action(self):
        if not self.hub or self.hub.blocked is None:
            return True
        if self.hub.blocked is HUB_PENDING:
            messagebox.showerror(t('title_error'), t('err_wait_hub'), parent=self.root)
        else:
            self.show_other_tool()
        return False

    def show_other_tool(self):
        messagebox.showerror(t('title_error'), t('err_other_tool', name=other_tool(self.hub, i18n.get_language())),
                             parent=self.root)

    def check_admin(self):
        return check_steam_admin(
            self.root, self.window, i18n.get_language(), hub=self.hub,
            on_decline=lambda msg: self.write(msg, 'warn'),
            on_close=self.close,
            ask=messagebox.askyesno, error=messagebox.showerror,
            title_error=t('title_error'),
            frozen_args='--run auto-labyrinth/app.py' if os.environ.get('ARKYSUITE_DATA') else None,
        )

    def ready_window(self):
        if not self.find_window():
            messagebox.showerror('Epic Seven', t(self.emu.not_found_error_key()), parent=self.root)
            return False
        if self.emulator_mode():
            if not hasattr(laby, 'EmuWindow'):
                messagebox.showerror(t('title_error'), t('err_emu_unsupported'), parent=self.root)
                return False
            return self.emu.ready_emulator()
        if not self.check_admin():
            return False
        return self.ensure_game_size()

    def start(self):
        if self.closing or self.state in BUSY or not self.hub_allows_game_action():
            return
        if not self.save_settings():
            return
        if not self.ready_window():
            return
        with TapRight() as right:
            if right:
                self.begin_run(right)
            else:
                self.show_other_tool()

    def begin_run(self, right):
        if self.cfg.pin_game:
            self.pin_game(True)
        self.emu.remember_devices()
        self.log_view.clear()
        self.tabs.select(0)
        w, h = self.window.size if self.emulator_mode() else self.window.client_size()
        where = (f'{self.window.emulator} ({device_text(self.window.serial)}, {w} × {h})' if self.emulator_mode()
                 else f'Steam ({w} × {h})')
        self.write(t('log_source', where=where))
        make = ExploreBot if self.cfg.mode == 'explore' else LabyrinthBot
        self.bot = make(self.window, self.cfg, on_log=self.on_log, on_update=self.on_update,
                        on_activity=usage_stats.for_run('auto-labyrinth'),
                        on_crash=lambda e: error_reports.capture('auto-labyrinth', type(e), e, e.__traceback__))
        run_records.start_log(self.bot.logfile, VERSION, APP_TITLE, where, i18n.get_language(), self.run_settings())
        self.elapsed = 0.0
        self.forget_history_undo()
        self.set_state('running')
        if self.hub:
            self.hub.report(busy=True)
        self.bot.start()
        right.until(self.bot.thread)
        self.render()
        if self.cfg.tracker:
            self.show_tracker()

    def record(self):
        if self.closing or self.state in BUSY or not self.hub_allows_game_action():
            return
        if not self.find_window():
            messagebox.showerror('Epic Seven', t('err_no_window'), parent=self.root)
            return
        self.rec = Recorder(self.window, on_log=self.on_log)
        self.set_state('recording')
        self.rec.start()

    def toggle_pause(self):
        if self.state != 'running' or not self.bot:
            return
        if self.bot.pause_requested:
            self.bot.resume()
        else:
            self.bot.request_pause()
        self.render()

    def stop(self):
        if self.state not in ('running', 'recording'):
            return
        job = self.rec if self.state == 'recording' else self.bot
        if job:
            job.stop()
        self.set_state('stopping')
        self.render()

    def close(self):
        if self.closing:
            return
        if self.state in BUSY:
            if not (self.hub and self.hub.gone) and not messagebox.askyesno(t('title_running'), t('ask_close'), parent=self.root):
                return False
            self.closing = True
            self.stop()
            return
        self.finish_close()

    def finish_close(self):
        self.hide_tracker()
        if self.hotkey_handle:
            self.hotkey_handle.remove()
            self.hotkey_handle = None
        self.capturing_hotkey = False
        try:
            self.save_settings(quiet=True)
        finally:
            try:
                if self.window.alive():
                    self.pin_game(False)
            finally:
                try:
                    self.emu.close()
                finally:
                    self.root.destroy()


_APP = None
_LAST_ERROR = ''


@error_reports.captured_after('auto-labyrinth')
def report_error(exc, val, tb):
    """pythonw has no console: write UI errors to logs/app_error.log and offer to report them."""
    global _LAST_ERROR
    os.makedirs(LOGS, exist_ok=True)
    with open(os.path.join(LOGS, 'app_error.log'), 'a', encoding='utf-8') as f:
        f.write(f'--- {datetime.now():%Y-%m-%d %H:%M:%S}\n{"".join(traceback.format_exception(exc, val, tb))}')
    text_err = f'{val!r}'
    error = ''.join(traceback.format_exception_only(exc, val)).strip()
    _LAST_ERROR = '\n'.join([error] + [frame.rstrip() for frame in traceback.format_tb(tb)[-3:]])
    try:
        asked = _APP is not None and report.ask_after_error(
            _APP.root, _APP.report_context(), _APP.skin.colors, i18n.get_language(), text_err)
    except Exception:
        asked = False
    if not asked:
        messagebox.showerror(t('title_error'), f'{text_err}\n{t("err_details")}')


def main():
    global _APP
    if not single_instance('Local\\E7AutoLabyrinth', APP_TITLE, tk_only=False):
        return
    root = EmbeddedRoot(*sys.argv[2:4]) if sys.argv[1:2] == ['--embed'] else tk.Tk()
    root.report_callback_exception = report_error
    _APP = App(root)
    root.mainloop()


if __name__ == '__main__':
    main()
