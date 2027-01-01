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


sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared'))
import numpy_threads

numpy_threads.limit(1)
import error_reports
import hub_link
import i18n
import message_box as messagebox
import report
import history_ui
import run_records
import usage_stats
from adb_game import detect_emulators, enable_bluestacks_adb
from emu_source import EmulatorSource, device_text
from hotkey import Hotkey, HotkeyTaken, MissedKeyWatch, handle_capture_key, hotkey_ok, hotkey_text
from hub_link import TOOL_SIZE, VERSION, EmbeddedRoot, remember_topmost, topmost_before
from i18n import t
from arb import (ASSETS, BASE_H, BASE_W, DATA, LOGS, EmuWindow, GameWindow, Recorder,
                  RepeatBot, Settings, delete_history, read_history, restore_history)
from steam_window import auto_size, check_admin as check_steam_admin, needs_resize
from numfmt import NO_DATA, compact_number, grouped
from run_log import LogView
from run_waits import MIN_CONTENT_W
from ui_style import (ADV_FIELD_W, BTN_GAP, CARD_GAP, CARD_PAD, COL_GAP, FIELD_GAP, FONT_BODY, FONT_VALUE, INFO_GAP,
                      INSET, LEFT_COL, LINK_GAP, MARGIN, PALETTES, PANE_PAD, THEME_ICON, TILE_PAD, TITLE_GAP,
                      CollapsibleSection, EstimateLabel, IconBar, Placeholder, Skin, Tip, apply_base_styles, apply_settings_control_height, attention, color_dropdown, dark_title_bar,
                      flash_taskbar, info_button, on_screen, play_sound, show_help, show_value, slide_switch,
                      status_text, theme_transition)

APP_TITLE = 'Auto Repeat Battle'
FONT = 'Segoe UI'
LOG_COLORS = {'time': 'muted', 'info': 'fg', 'win': 'accent', 'warn': 'warn', 'error': 'bad', 'done': 'ok'}
STATUS = {'idle': 'muted', 'running': 'ok', 'recording': 'accent', 'stopping': 'warn', 'done': 'ok',
          'stopped': 'muted', 'failed': 'bad', 'pausing': 'muted', 'paused': 'muted', 'waiting': 'warn',
          'waiting_story': 'warn'}
WAIT_REASONS = {'waiting': 'prog_game_minimized', 'waiting_story': 'prog_story_team'}
BUSY = ('running', 'recording', 'stopping')
DEV = '--dev' in sys.argv or os.environ.get('ARKYSUITE_DEV') == '1'
HISTORY_COLUMNS = [('started', 'col_started', 112), ('minutes', 'col_min', 56), ('battles', 'col_battles', 104),
                   ('leif', 'col_leif', 56), ('outcome', 'col_outcome', 70)]


def duration(seconds):
    seconds = int(max(0, seconds))
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f'{h}:{m:02d}:{s:02d}' if h else f'{m}:{s:02d}'


class App:
    def __init__(self, root):
        self.root = root
        self.hub = root if isinstance(root, EmbeddedRoot) else None
        if not self.hub:
            root.withdraw()
        self.cfg = Settings.load()
        if self.hub:
            self.cfg.theme, self.hub.on_theme = self.hub.theme, self.set_theme
            self.cfg.language, self.hub.on_language = self.hub.language or self.cfg.language, self.set_language
            if self.hub.sound is not None:
                self.cfg.sound = self.hub.sound
            if self.hub.pin_game is not None:
                self.cfg.pin_game = self.hub.pin_game
            self.hub.on_sound = lambda v: self.set_sound(v, from_hub=True)
            self.hub.on_pin_game = lambda v: self.set_pin_game(v, from_hub=True)
            self.hub.report(sound=bool(self.cfg.sound), pin_game=bool(self.cfg.pin_game))
        if self.cfg.theme not in PALETTES:
            self.cfg.theme = 'light'
        i18n.set_language(self.cfg.language)
        self.cfg.language = i18n.get_language()
        self._texts = []
        self._lockable = []
        self._pinned = set()
        self._hints = []
        self.bot = None
        self.rec = None
        self.state = 'idle'
        self.elapsed = 0.0
        self.tracker = None
        self.hotkey_handle = None
        self.missed_key_watch = None
        self.capturing_hotkey = False
        self._called = False
        self.history_reasons = {}
        self.msgs = queue.Queue()
        self.steam_window = GameWindow()
        root.title(APP_TITLE)
        root.resizable(False, False)
        if on_screen(self.cfg.app_pos):
            root.geometry(f'+{self.cfg.app_pos[0]}+{self.cfg.app_pos[1]}')
        self.style = ttk.Style(root)
        self.skin = Skin(root, self.style)
        messagebox.setup(root, lambda: (self.skin.colors, i18n.get_language()))
        self.style.theme_use('clam')
        self.skin.apply(PALETTES[self.cfg.theme])

        px = self.skin.px
        main = ttk.Frame(root, padding=self.skin.pad(MARGIN))
        main.pack(fill='both', expand=True)
        self.report_ctx = {'tool': APP_TITLE, 'key': 'auto-repeat-battle', 'version': VERSION, 'data': DATA,
                           'run_details': self.report_run, 'details': self.report_details,
                           'last_error': lambda: self.emu.hide_devices(_LAST_ERROR),
                           'log_tail': lambda: self.emu.hide_devices(self.log_view.text()),
                           'make_file': self.report_files, 'game_pictures': self.report_pictures,
                           'list_runs': self.report_run_choices, 'for_run': self.report_ctx_for_run,
                           'theme': lambda: self.cfg.theme, 'busy': lambda: self.state in BUSY,
                           'latest': report.latest_known}
        header = ttk.Frame(main)
        header.pack(fill='x', pady=(0, px(CARD_GAP)))
        self.status_label = ttk.Label(header, text='', style='muted.Pill.TLabel')
        self.status_label.pack(side='left')
        self.bar = IconBar(header, self.skin, {'sound': self.toggle_sound, 'pin': self.toggle_pin,
                                               'size': self.show_tracker, 'theme': self.toggle_theme},
                           dict.fromkeys(IconBar.ORDER, ''), lang=i18n.get_language,
                           report=self.open_report)
        self.bar.frame.pack(side='right')
        lang_row = ttk.Frame(header)
        if not self.hub:
            lang_row.pack(side='right', padx=(0, px(LINK_GAP)))
        self.lang_box = ttk.Combobox(lang_row, state='readonly', width=11, values=list(i18n.LANGUAGES.values()),
                                     style='TCombobox')
        self.lang_box.current(list(i18n.LANGUAGES).index(self.cfg.language))
        self.lang_box.bind('<<ComboboxSelected>>', lambda e: self.change_language())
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
            base=(BASE_W, BASE_H), t=t, tr=self._tr, get_lang=i18n.get_language,
            palette=self.palette, is_bot=lambda: self.state in BUSY,
            is_pinned=lambda: self.cfg.pin_game, pinned_hwnds=self._pinned,
            pin_game=lambda on: self.pin_game(on), fit_window=self.fit_window,
            log=lambda msg, level='info': self.write(msg, level),
            save_settings=lambda: self.save_settings(quiet=True),
            on_title=self.show_title, on_steam_status=self._show_steam_status,
            lock_on_search=lambda: (self.start_btn, self.rec_btn),
            settings_widgets=self._lockable, hints=self._hints,
            saved_source=self.cfg.source, adb_serial=self.cfg.adb_serial or '',
            emulator_choice=self.cfg.emulator_choice or (),
            adb_cls=lambda: EmuWindow, detect_fn=lambda: detect_emulators(),
            enable_adb_fn=lambda: enable_bluestacks_adb(),
            ask_fn=lambda title, msg: messagebox.askokcancel(title, msg, parent=self.root),
            err_fn=lambda title, msg: messagebox.showerror(title, msg, parent=self.root))
        head, sec = self.section(left, 'sec_game')
        self.emu.build_game_card(sec, status_header=head)
        self.source_var, self.win_label = self.emu.source_var, self.emu.win_label
        self.device_box, self.adb_var = self.emu.device_box, self.emu.adb_var

        head, sec = self.section(left, 'sec_modes')
        self.help_button(head, 'sec_modes', 'msg_modes_help')
        sec.columnconfigure(0, weight=1)
        track = self.skin.segments(sec)
        track.grid(row=0, column=0, columnspan=2, sticky='ew', pady=(0, px(FIELD_GAP)))
        track.columnconfigure((0, 1), weight=1, uniform='mode')
        if self.cfg.mode not in ('repeat', 'story'):
            self.cfg.mode = 'repeat'
        self.mode_var = tk.StringVar(value=self.cfg.mode)
        for col, (value, key) in enumerate((('repeat', 'mode_repeat'), ('story', 'mode_story'))):
            seg = self._tr(ttk.Radiobutton(track, variable=self.mode_var, value=value, style='Seg.TRadiobutton',
                                           command=self.change_mode), key)
            seg.grid(row=0, column=col, sticky='ew')
            self._lockable.append((seg, 'normal'))
        self.runs_var, self.runs_entry = self.number_row(sec, 'lbl_runs', self.cfg.runs or '', 1, no_limit=True, top=0)
        self.runs_label = next(w for w in sec.grid_slaves(row=1, column=0))
        auto_cell = ttk.Frame(sec, style='CardInner.TFrame')
        auto_cell.grid(row=2, column=0, columnspan=2, sticky='w')
        self.add_check(auto_cell, 'opt_auto_always_on', 'auto_always_on')

        head, sec = self.section(left, 'sec_limits')
        self.help_button(head, 'sec_limits', 'msg_limits_help')
        sec.columnconfigure(0, weight=1)
        buy_cell = ttk.Frame(sec, style='CardInner.TFrame')
        buy_cell.grid(row=0, column=0, columnspan=3, sticky='w')
        self.buy_var = self.add_check(buy_cell, 'opt_buy_energy', 'buy_energy_with_leif', command=self.update_leif_row)
        self.leif_var, self.leif_entry = self.number_row(sec, 'lbl_max_leif', self.cfg.max_leif or '', 1,
                                                         no_limit=True, off=lambda: not self.buy_var.get())
        self.leif_label = sec.grid_slaves(row=1, column=0)[0]
        self.leif_label.configure(compound='right', image=self.skin.item_icon(ASSETS, 'leif', 16))
        self.stamina = EstimateLabel(sec, self.skin, text_style='Card.TLabel',
                                     image=self.skin.item_icon(ASSETS, 'stamina', 16))
        self.stamina_tip = Tip(self.stamina, '', wrap=self.skin.px(220), left=True)
        self.stamina.grid(row=1, column=1, sticky='e', padx=(0, self.skin.px(BTN_GAP)), pady=(self.skin.px(FIELD_GAP), 0))
        self.leif_entry.grid_configure(column=2)
        self.leif_var.trace_add('write', lambda *_: self.update_stamina())
        self.update_stamina()
        self.minutes_var, self.minutes_entry = self.number_row(sec, 'lbl_max_minutes',
                                                               f'{self.cfg.max_minutes:g}' if self.cfg.max_minutes
                                                               else '', 2, decimal=True, no_limit=True)
        self.timeout_var, self.timeout_entry = self.number_row(sec, 'lbl_timeout',
                                                               f'{self.cfg.battle_timeout_min:g}', 3, decimal=True)

        for entry in (self.minutes_entry, self.timeout_entry):
            entry.grid_configure(column=2)

        head, sec = self.section(left, 'sec_options')
        self.options_help_btn = self.help_button(head, 'sec_options', 'msg_options_help')
        self.add_switch(sec, 'opt_tracker', 'tracker')
        self.add_check(sec, 'opt_tap_delay', 'tap_delay')
        self.add_check(sec, 'opt_tap_offset', 'tap_offset')

        self.advanced = CollapsibleSection(left, self.skin, on_toggle=lambda opened: self.fit_window())
        self._tr(self.advanced.label, 'adv_title')
        adv = self.advanced.body
        self.steam_adv, self.emu_adv, self.emu_restore = self.emu.build_adv_frames(adv)
        self.restore_var = self.add_check(self.steam_adv, 'auto_restore', 'auto_restore')
        self.add_check(self.emu_restore, 'auto_restore', 'auto_restore', var=self.restore_var)
        row = ttk.Frame(adv, style='CardInner.TFrame')
        row.pack(fill='x', pady=(px(4), 0))
        row.columnconfigure(0, weight=1)
        row.columnconfigure(1, minsize=px(ADV_FIELD_W))
        self._tr(ttk.Label(row, style='Card.TLabel'), 'opt_hotkey').grid(row=0, column=0, sticky='w', padx=(0, px(BTN_GAP)))
        if not hotkey_ok(self.cfg.stop_hotkey):
            self.cfg.stop_hotkey = 'f8'
        self.hotkey_btn = ttk.Button(row, text=hotkey_text(self.cfg.stop_hotkey), width=14,
                                     command=self.capture_hotkey, style='Card.TButton')
        self.hotkey_btn.grid(row=0, column=1, sticky='ew')
        self.hotkey_btn.bind('<KeyPress>', self.on_hotkey_key)
        self.hotkey_btn.bind('<FocusOut>', lambda e: self.end_hotkey_capture())
        self._lockable.append((self.hotkey_btn, 'normal'))

        row = ttk.Frame(left)
        row.pack(side='bottom', fill='x', pady=(px(2), 0))
        row.columnconfigure(0, weight=1, uniform='buttons')
        row.columnconfigure(1, weight=2, uniform='buttons')
        self.start_btn = self._tr(ttk.Button(row, command=self.start, style='Big.Accent.TButton'), 'btn_start')
        self.stop_btn = ttk.Button(row, command=self.stop, style='Big.Danger.TButton', state='disabled')
        self.pause_btn = ttk.Button(row, text=t('btn_pause'), command=self.toggle_pause, state='disabled',
                                    style='Big.TButton')
        self.rec_btn = self._tr(ttk.Button(row, command=self.record, style='Big.TButton'), 'btn_record')
        self.show_actions(False)

        cards = ttk.Frame(right)
        cards.pack(fill='x')
        self.card_values = {}
        self.card_titles = {}
        for i, key in enumerate(('runs', 'leif', 'time')):
            card = ttk.Frame(cards, style='Card.TFrame', padding=self.skin.pad(TILE_PAD))
            card.grid(row=0, column=i, sticky='nsew', padx=(0 if i == 0 else px(CARD_GAP), 0))
            cards.columnconfigure(i, weight=1, uniform='card')
            self.card_titles[key] = self._tr(ttk.Label(card, style='CardTitle.TLabel'), 'card_' + key)
            self.card_titles[key].pack(anchor='w')
            icon = self.skin.item_icon(ASSETS, 'leif', 24, gap=BTN_GAP) if key == 'leif' else ''
            self.card_values[key] = ttk.Label(card, image=icon, compound='left')
            show_value(self.card_values[key], NO_DATA)
            self.card_values[key].pack(anchor='w')
        self.progress = ttk.Progressbar(right, mode='determinate', maximum=1.0, style='Run.Horizontal.TProgressbar')
        self.progress.pack(fill='x', pady=(px(CARD_GAP), 0))
        self.progress_label = ttk.Label(right, text='', style='Muted.TLabel', wraplength=300, justify='left')
        self.progress.bind('<Configure>', lambda e: self.progress_label.config(
            wraplength=max(200, e.width - px(INSET))))
        self.progress_label.pack(anchor='w', padx=(px(INSET), 0))

        self.tabs = ttk.Notebook(right)
        self.tabs.pack(fill='both', expand=True, pady=(px(CARD_GAP), 0))
        tab = self.skin.pane(self.tabs)
        self.tabs.add(tab)
        log_bottom = ttk.Frame(tab, style='Log.TFrame', padding=self.skin.pad((INSET - PANE_PAD, 8, INSET - PANE_PAD, 4)))
        log_bottom.pack(side='bottom', fill='x')
        ttk.Frame(tab, style='PaneLine.TFrame', height=1).pack(side='bottom', fill='x')
        self._copied_job = None
        self.log_copied_label = ttk.Label(log_bottom, text='', style='Log.Muted.TLabel')
        self.log_copied_label.pack(side='left')
        log_actions = ttk.Frame(log_bottom, style='Log.TFrame')
        log_actions.pack(side='right')
        self.clear_log_btn = self._tr(ttk.Button(log_actions, command=self.clear_log, style='Ghost.Log.TButton'), 'btn_clear_log')
        self.clear_log_btn.pack(side='left', padx=(0, px(8)))
        self.copy_log_btn = self._tr(ttk.Button(log_actions, command=self.copy_log, style='Log.TButton'), 'btn_copy_log')
        self.copy_log_btn.pack(side='left')
        self.log_box = tk.Text(tab, height=8, width=48, state='disabled', font=self.skin.font(FONT_BODY),
                               relief='flat', borderwidth=0, highlightthickness=0, wrap='word',
                               padx=px(INSET - PANE_PAD), pady=px(1), spacing1=1)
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
        self.update_leif_row()
        self.emu.show_source()
        if self.hub:
            self.emu.show_window_status()
            root.after(20, lambda: root.winfo_exists() and self.emu.find_game(
                then=lambda: self.cfg.pin_game and self.emu.window_found and self.pin_game(True)))
        else:
            self.emu.find_game(then=lambda: self.cfg.pin_game and self.emu.window_found and self.pin_game(True))
        self.load_history()
        self.render()
        self._showing_hint = True
        self.write(t('hint'), 'info', stamp=False)
        self.setup_hotkey(self.cfg.stop_hotkey)
        self.stop_btn.config(text=self.stop_text())
        self._min_size = tuple(self.skin.px(n) for n in TOOL_SIZE)
        self.advanced.toggle()
        self.advanced.toggle()
        if not self.hub:
            root.deiconify()
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.after(100, self.pump)
        root.after(2000, self.watch_window)
        global _APP
        _APP = self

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

    def help_button(self, parent, title, message):
        button = info_button(parent, self.skin, lambda: show_help(self.root, self.skin.colors, t(title), t(message),
                                                                  i18n.get_language()), i18n.get_language)
        button.pack(side='left', padx=(self.skin.px(INFO_GAP), 0))
        return button

    def number_entry(self, parent, value, row, decimal=False, no_limit=False, off=None, top=None):
        top = FIELD_GAP if row > 0 and top is None else (top or 0)
        pady = (self.skin.px(top) if top else 0, 0)
        var = tk.StringVar(value=str(value))
        pattern = r'\d*([.,]\d*)?' if decimal else r'\d*'
        entry = ttk.Entry(parent, textvariable=var, width=7, justify='right', validate='key',
                          validatecommand=(parent.register(lambda text: re.fullmatch(pattern, text) is not None), '%P'))
        entry.grid(row=row, column=1, sticky='e', pady=pady)
        var.trace_add('write', lambda *a: entry.config(style='TEntry'))
        self._lockable.append((entry, 'normal'))
        if no_limit:
            hint = Placeholder(entry, var, off=off)
            self._tr(hint.hint, 'ph_no_limit')
            self._hints.append(hint)
        return var, entry

    def number_row(self, parent, key, value, row, decimal=False, no_limit=False, off=None, top=None):
        if parent.grid_size() == (0, 0):
            parent.columnconfigure(0, weight=1)
        top = FIELD_GAP if row > 0 and top is None else (top or 0)
        self._tr(ttk.Label(parent, style='Card.TLabel'), key).grid(
            row=row, column=0, sticky='w', padx=(0, self.skin.px(BTN_GAP)),
            pady=(self.skin.px(top) if top else 0, 0))
        return self.number_entry(parent, value, row, decimal=decimal, no_limit=no_limit, off=off, top=top)

    def add_check(self, parent, key, attr, command=None, pady=0, var=None):
        """UX.md §1: checkboxes are for options that only act on Start (locked while running)."""
        return self._option(parent, key, attr, 'TCheckbutton', True, command, pady, var)

    def add_switch(self, parent, key, attr, pady=0):
        return self._option(parent, key, attr, 'Switch.TCheckbutton', False, None, pady, None)

    def _option(self, parent, key, attr, style, lock, command, pady, var):
        var = var if var is not None else tk.BooleanVar(value=bool(getattr(self.cfg, attr)))
        pady = self.skin.px(pady) if pady else 0
        check = self._tr(ttk.Checkbutton(parent, variable=var, style=style), key)
        check.pack(anchor='w', pady=(pady, 0))

        def changed(*_):
            setattr(self.cfg, attr, bool(var.get()))
            if style.startswith('Switch'):
                slide_switch(check, bool(var.get()))
            if command:
                command()
            self.save_settings(quiet=True)
        var.trace_add('write', changed)
        if lock:
            self._lockable.append((check, 'normal'))
        return var

    def update_stamina(self):
        try:
            amount = int(self.leif_var.get()) * 80
        except ValueError:
            self.stamina.grid_remove()
            self.stamina_tip.text = ''
            return
        text, rounded = compact_number(amount)
        self.stamina.configure(text=f'≈{text}' if rounded else text)
        self.stamina_tip.text = t('stamina_equiv', n=f'{amount:,}')
        self.stamina.grid()

    def update_leif_row(self):
        on = self.buy_var.get() and self.state not in BUSY
        self.leif_entry.config(state='normal' if on else 'disabled')
        for label in (self.leif_label, self.stamina):
            label.state(['!disabled' if on else 'disabled'])
        for hint in self._hints:
            if hint.entry is self.leif_entry:
                hint.refresh()

    def update_mode_labels(self):
        story = self.mode_var.get() == 'story'
        self.runs_label.config(text=t('lbl_stages' if story else 'lbl_runs'))
        self.card_titles['runs'].config(text=t('card_stages' if story else 'card_runs'))

    def change_mode(self):
        self.cfg.mode = self.mode_var.get()
        self.update_mode_labels()
        self.save_settings(quiet=True)
        for hint in self._hints:
            hint.refresh()

    def show_actions(self, busy):
        for btn in (self.rec_btn, self.start_btn, self.pause_btn, self.stop_btn):
            btn.grid_forget()
        if busy:
            self.pause_btn.grid(row=0, column=0, sticky='ew')
            self.stop_btn.grid(row=0, column=1, sticky='ew', padx=(self.skin.px(BTN_GAP), 0))
        elif DEV:
            self.rec_btn.grid(row=0, column=0, sticky='ew')
            self.start_btn.grid(row=0, column=1, sticky='ew', padx=(self.skin.px(BTN_GAP), 0))
        else:
            self.start_btn.grid(row=0, column=0, columnspan=2, sticky='ew')

    def render_bar(self):
        bar, sound, pin = self.bar, self.cfg.sound, self.cfg.pin_game
        bar.show('sound', 'bell' if sound else 'bell_off', on=sound,
                 tip=t('tip_sound_turn_off' if sound else 'tip_sound_turn_on'))
        bar.show('pin', 'pin' if pin else 'pin_off', on=pin, tip=t('tip_unpin' if pin else 'tip_pin'))
        bar.show('size', 'shrink', enabled=self.state in ('running', 'stopping'), tip=t('tip_tracker'))
        bar.show('theme', THEME_ICON[self.cfg.theme],
                 tip=t('tip_to_light' if self.cfg.theme == 'dark' else 'tip_to_dark'))

    def toggle_sound(self):
        self.set_sound(not self.cfg.sound, from_hub=False)

    def set_sound(self, value, from_hub=False):
        value = bool(value)
        if from_hub and value == bool(self.cfg.sound):
            return
        self.cfg.sound = value
        self.render_bar()
        self.save_settings(quiet=True)
        if self.hub:
            self.hub.report(sound=value)
        if not from_hub and value:
            play_sound(True)

    def toggle_pin(self):
        self.set_pin_game(not self.cfg.pin_game, from_hub=False)

    def set_pin_game(self, value, from_hub=False):
        value = bool(value)
        if from_hub and value == bool(self.cfg.pin_game):
            return
        self.cfg.pin_game = value
        self.render_bar()
        if not from_hub:
            self.apply_pin()
        elif self.window.alive():
            self.pin_game(value)
        self.save_settings(quiet=True)
        if self.hub:
            self.hub.report(pin_game=value)

    def fit_window(self):
        """The minimum size only grows (largest the content ever needed), so opening or closing Advanced never resizes
        the window."""
        self.root.update_idletasks()
        need = self.root.winfo_reqwidth(), self.root.winfo_reqheight()
        self._min_size = tuple(max(a, b) for a, b in zip(self._min_size, need))
        self.root.minsize(*self._min_size)

    def change_language(self):
        self.lang_box.selection_clear()
        self.cfg.language = list(i18n.LANGUAGES)[self.lang_box.current()]
        i18n.set_language(self.cfg.language)
        self.retranslate()
        self.save_settings(quiet=True)
        if self.hub:
            self.hub.report(language=self.cfg.language)

    def set_language(self, code):
        """Called by the hub window when the user changed the language in another tool."""
        if code in i18n.LANGUAGES and code != self.cfg.language:
            self.lang_box.current(list(i18n.LANGUAGES).index(code))
            self.change_language()

    def retranslate(self):
        for widget, key, kw in self._texts:
            widget.config(text=t(key, **kw))
        if self.capturing_hotkey:
            self.hotkey_btn.config(text=t('hotkey_press'))
        self.stop_btn.config(text=self.stop_text())
        if self.tracker:
            self.tr_stop.config(text=self.stop_btn.cget('text'))
        self.tabs.tab(0, text=t('tab_log'))
        self.tabs.tab(1, text=t('tab_history'))
        for name, key, _ in HISTORY_COLUMNS:
            self.history.heading(name, text=t(key), anchor='w' if name in ('started', 'outcome') else 'e')
        self.render_bar()
        self.update_mode_labels()
        self.update_stamina()
        self.show_title()
        self.emu.show_window_status()
        self.load_history()
        if getattr(self, '_showing_hint', False):
            self.log_view.clear()
            self.write(t('hint'), 'info', stamp=False)
            self._showing_hint = True
        self.render()

    def set_theme(self, theme):
        if theme in PALETTES and theme != self.cfg.theme:
            self.cfg.theme = theme
            self.apply_theme()
            self.save_settings(quiet=True)

    def toggle_theme(self):
        if self.hub and self.hub.request_theme_toggle():
            return
        new_theme = 'dark' if self.cfg.theme == 'light' else 'light'
        if self.hub:
            self.set_theme(new_theme)
        else:
            theme_transition(self.root, lambda: self.set_theme(new_theme))

    def palette(self):
        return PALETTES[self.cfg.theme]

    def apply_theme(self):
        c = self.palette()
        s = self.style
        s.theme_use('clam')
        self.skin.apply(c)
        apply_base_styles(s, c, FONT)
        apply_settings_control_height(s, self.skin.px)
        s.configure('Muted.TLabel', foreground=c['muted'])
        font = self.skin.font
        s.configure('Help.TLabel', background=c['card'], foreground=c['accent'], font=font(FONT_BODY + ('underline',)))
        s.configure('CardTitle.TLabel', background=c['card'], foreground=c['muted'], font=font(FONT_BODY))
        s.configure('CardValue.TLabel', background=c['card'], foreground=c['fg'], font=font(FONT_VALUE))
        s.map('TEntry', foreground=[('disabled', c['disabled'])])
        s.configure('TCombobox', background=c['bg'], foreground=c['fg'])
        s.map('TCombobox', foreground=[('readonly', c['fg'])], selectbackground=[('readonly', c['panel'])],
              selectforeground=[('readonly', c['fg'])])
        s.configure('Run.Horizontal.TProgressbar', background=c['bg'], troughcolor=c['hover'], bordercolor=c['hover'],
                    thickness=self.skin.tight(6))
        s.configure('TNotebook.Tab', background=c['bg'], foreground=c['muted'], padding=self.skin.tight((12, 3, 12, 5)))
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
        self.render_bar()
        self.emu.show_window_status()
        dark = self.cfg.theme == 'dark'
        dark_title_bar(self.root, dark)
        if self.tracker:
            self.tracker.configure(bg=c['bg'])
            dark_title_bar(self.tracker, dark)
        if self.hub:
            self.hub.report(theme=self.cfg.theme)

    @property
    def window(self):
        return self.emu.window

    def emulator_mode(self):
        return self.emu.emulator_mode()

    def show_title(self):
        self.root.title(APP_TITLE + ' - ' + t('src_emulator' if self.emulator_mode() else 'src_steam'))

    def find_window(self):
        return self.emu.find_window()

    def _show_steam_status(self):
        c = self.palette()
        if not self.emu.window_found:
            self.win_label.config(text=t('win_missing'), foreground=c['bad'])
        elif self.window.minimized():
            self.win_label.config(text=t('win_minimized'), foreground=c['warn'])
        else:
            w, h = self.window.client_size()
            ok = not needs_resize(w, h)
            self.win_label.config(text=t('win_found', w=w, h=h), foreground=c['ok'] if ok else c['warn'])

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
        w, h = auto_size(cw)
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
        if not self.window.alive() and not self.find_window():
            return
        if not self.pin_game(self.cfg.pin_game):
            self.write(t('pin_fail'), 'warn')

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
        return before is None or self.window.set_topmost(before)

    def on_log(self, msg, level='info'):
        self.msgs.put(('log', msg, level))

    def on_update(self, bot):
        self.msgs.put(('update', None, None))

    def write(self, msg, level='info', stamp=True):
        if stamp:
            self._showing_hint = False
        self.log_view.add(msg, level, stamp=stamp)

    def pump(self):
        try:
            while True:
                kind, msg, level = self.msgs.get_nowait()
                if kind == 'log':
                    self.write(msg, level)
        except queue.Empty:
            pass
        if self.state in ('running', 'stopping') and self.bot and not self.bot.thread.is_alive():
            self.finish(self.bot.outcome or 'failed')
        elif self.state in ('recording', 'stopping') and self.rec and not self.rec.thread.is_alive():
            self.rec = None
            self.set_state('idle')
        self.render()
        self.root.after(100 if self.state in BUSY else 200, self.pump)

    def set_state(self, state):
        self.state = state
        busy = state in BUSY
        self.show_actions(busy)
        self.start_btn.config(state='disabled' if busy else 'normal')
        self.rec_btn.config(state='disabled' if busy else 'normal')
        self.stop_btn.config(state='normal' if busy and state != 'stopping' else 'disabled')
        self.pause_btn.config(state='normal' if state == 'running' else 'disabled')
        if busy and self.capturing_hotkey:
            self.end_hotkey_capture()
        for widget, normal in self._lockable:
            widget.config(state='disabled' if busy else normal)
        self.update_leif_row()
        self.emu.update_device_box()
        self.render_bar()
        if self.tracker:
            self.tr_stop.config(state=self.stop_btn.cget('state'))
            self.tr_pause.config(state=self.pause_btn.cget('state'))
        if hasattr(self, 'history_reason'):
            self.show_history_reason()
        self.render()

    def finish(self, outcome):
        self.set_state(outcome)
        self.hide_tracker()
        self.load_history()
        if self.cfg.sound and outcome != 'stopped':
            play_sound(outcome == 'done')
        flash_taskbar(ctypes.windll.user32.GetAncestor(self.root.winfo_id(), 2))
        if outcome == 'failed':
            reason = getattr(self, 'reason_label', None)
            msg = reason.cget('text') if reason is not None else ''
            report.ask_after_error(self.root, self.report_ctx, self.skin.colors, i18n.get_language(), msg or 'Run failed')

    def render(self):
        bot = self.bot
        shown = self.state
        if shown == 'running' and bot and bot.waiting:
            shown = 'waiting_story' if getattr(bot, 'waiting_reason', '') == 'story_team' else 'waiting'
        elif shown == 'running' and bot and bot.pause_requested:
            shown = 'paused' if bot.paused else 'pausing'
        status = status_text(t('st_' + shown))
        self.status_label.config(text=status, style=f'{STATUS[shown]}.Pill.TLabel')
        if self.hub:
            self.hub.report(status=[STATUS[shown], t('st_' + shown)], busy=self.state in ('running', 'stopping'))
        waiting_user = shown in ('waiting', 'waiting_story')
        if waiting_user and not self._called:
            self._called = True
            win = self.tracker or self.root
            attention(ctypes.windll.user32.GetAncestor(win.winfo_id(), 2), sound=self.cfg.sound)
        elif not waiting_user:
            self._called = False
        pausing = bool(bot and bot.pause_requested and self.state == 'running')
        self.pause_btn.config(text=t('btn_resume' if pausing else 'btn_pause'))
        if self.tracker:
            self.tr_pause.config(image=self.skin.bar_image('play' if pausing else 'pause'))
            self.tr_pause_tip.text = t('tip_tr_resume' if pausing else 'tip_tr_pause')
            self.tr_expand_tip.text = t('tip_tr_expand')
        if not bot:
            self.progress_label.config(text='')
            return
        runs, total = bot.runs_done, bot.cfg.runs
        total_text = f'{total:,}' if total else '∞'
        running = self.state in ('running', 'stopping')
        if running:
            self.elapsed = bot.elapsed()
        show_value(self.card_values['runs'], f'{runs:,} / {total_text}')
        show_value(self.card_values['leif'], f'{bot.leif_used:,}')
        show_value(self.card_values['time'], duration(self.elapsed))
        minutes = bot.cfg.max_minutes
        self.progress['value'] = (runs / total if total else min(1.0, self.elapsed / (minutes * 60)) if minutes
                                  else 0)
        if shown in WAIT_REASONS:
            self.progress_label.config(text=t(WAIT_REASONS[shown]))
        elif running and runs:
            if total:
                left = self.elapsed / runs * (total - runs)
                self.progress_label.config(text=t('eta', per=f'{self.elapsed / runs:.0f}', left=duration(left)))
            else:
                self.progress_label.config(text=t('eta_unlimited', per=f'{self.elapsed / runs:.0f}'))
        elif running:
            self.progress_label.config(text=t('first_battle'))
        else:
            marker = t('image', path='').rstrip()
            self.progress_label.config(text=(bot.result or '').split(marker)[0])
        if self.tracker:
            self.tr_status.config(text=status, style=f'{STATUS[shown]}.Pill.TLabel')
            runs_lbl = t('card_stages' if bot.cfg.mode == 'story' else 'card_runs')
            self.tr_runs.config(text=f'{runs_lbl} {runs:,} / {total_text}')
            self.tr_leif.config(text=f'{bot.leif_used:,}')
            self.tr_time.config(text=duration(self.elapsed))

    def show_tracker(self):
        if self.tracker or self.state not in ('running', 'stopping'):
            return
        self.cfg.app_pos = [self.root.winfo_x(), self.root.winfo_y()]
        tr = tk.Toplevel(self.root)
        tr.title(APP_TITLE)
        px = self.skin.px
        tr.resizable(False, False)
        tr.attributes('-topmost', True)
        frame = ttk.Frame(tr, padding=(px(12), px(8)))
        frame.pack(fill='both', expand=True)
        self.tr_status = ttk.Label(frame, text='', style='muted.Pill.TLabel')
        self.tr_status.pack(side='left', padx=(0, px(BTN_GAP)))
        self.tr_runs = ttk.Label(frame, text='')
        self.tr_runs.pack(side='left', padx=(0, px(CARD_GAP)))
        self.tr_leif = ttk.Label(frame, text='', style='Muted.TLabel', compound='left',
                                 image=self.skin.item_icon(ASSETS, 'leif', 16, gap=1))
        self.tr_leif.pack(side='left', padx=(0, px(CARD_GAP)))
        self.tr_time = ttk.Label(frame, text='', style='Muted.TLabel')
        self.tr_time.pack(side='left', padx=(0, px(CARD_GAP)))
        expand = ttk.Button(frame, image=self.skin.bar_image('expand'), style='Icon.TButton', command=self.hide_tracker)
        expand.pack(side='right', fill='y')
        self.tr_expand_tip = Tip(expand, '')
        self.tr_stop = ttk.Button(frame, text=self.stop_btn.cget('text'), command=self.stop,
                                  style='Danger.TButton', state=self.stop_btn.cget('state'))
        self.tr_stop.pack(side='right', padx=(0, px(BTN_GAP)))
        self.tr_pause = ttk.Button(frame, image=self.skin.bar_image('pause'), style='Icon.TButton',
                                   command=self.toggle_pause, state=self.pause_btn.cget('state'))
        self.tr_pause.pack(side='right', fill='y', padx=(0, px(BTN_GAP)))
        self.tr_pause_tip = Tip(self.tr_pause, '')
        tr.protocol('WM_DELETE_WINDOW', self.hide_tracker)
        pos = self.cfg.tracker_pos if on_screen(self.cfg.tracker_pos) else self.cfg.app_pos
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
            target = row.get('target', '')
            target_text = '∞' if target == '0' else grouped(target)
            iid = self.history.insert('', 'end', values=(
                row.get('started', '')[:16], row.get('minutes', ''), f"{grouped(row.get('battles', ''))}/{target_text}",
                grouped(row.get('leif', '')), t('out_' + outcome) if outcome in ('done', 'stopped', 'failed') else outcome))
            self.history_reasons[iid] = row.get('result', '')
            self.history_rows[iid] = row
            self.history_run_ids[iid] = row.get('started', '')

        def total(key):
            return sum(int(r.get(key) or 0) for r in rows if (r.get(key) or '0').isdigit())
        self.history_totals.config(text=t('hist_totals', runs=len(rows), battles=total('battles'),
                                          leif=total('leif')) if rows else '')
        if rows:
            self.history_totals.pack(side='top', fill='x', before=self.history_scroll)
            self.history_empty.place_forget()
        else:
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

    def copy_log(self):
        text = self.log_view.text()
        if not text:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.log_copied_label.config(text=t('log_copied'))
        if self._copied_job:
            self.root.after_cancel(self._copied_job)
        self._copied_job = self.root.after(2000, lambda: self.log_copied_label.config(text=''))

    def clear_log(self):
        self._showing_hint = False
        self.log_view.clear()

    def open_data_folder(self):
        os.makedirs(DATA, exist_ok=True)
        try:
            os.startfile(DATA)
        except OSError as e:
            self.write(t('err_open_data', e=e), 'warn')

    def open_report(self, kind='bug', run_id=None):
        return report.open_report(self.root, kind, self.report_ctx, self.skin.colors, i18n.get_language(), run_id=run_id)

    def report_run_choices(self, lang, include_id=None):
        return run_records.run_choices(self.report_runs(), lang, include_id=include_id)

    def report_ctx_for_run(self, run_id):
        ctx = dict(self.report_ctx)
        ctx['run_details'] = lambda r=run_id: self.report_run(selected=r)
        ctx['make_file'] = lambda r=run_id: self.report_files(selected=r)
        ctx['game_pictures'] = lambda r=run_id: self.report_pictures(selected=r)
        return ctx

    def report_details(self):
        """English labels. Only read the already found game window: no new search, no taps."""
        if self.emulator_mode():
            w = self.emu.emu_window
            game = (f'{w.emulator} ({device_text(w.serial)}, {w.size[0]}x{w.size[1]})' if self.emu.window_found
                    else f'emulator not connected ({"searching" if self.emu.searching else w.problem or "not found"})')
        elif not self.window.alive():
            game = 'not found'
        elif self.window.minimized():
            game = 'minimized'
        else:
            w, h = self.window.client_size()
            game = f'{w}x{h}' + (' (not 16:9 or narrower than 960)' if needs_resize(w, h) else '')
        lines = [('Game window', game), ('Run state', self.state),
                 ('Options', self.settings_line(('pin_game', 'tracker', 'stop_hotkey')))]
        return [(label, self.emu.hide_devices(str(val))) for label, val in lines]

    def settings_line(self, keys):
        """Only booleans, numbers or known choices (report.settings_text)."""
        cfg = dict(asdict(self.cfg), source=self.source_var.get())
        choices = {'source': ('steam', 'emulator'), 'mode': ('repeat', 'story'),
                   'stop_hotkey': (cfg['stop_hotkey'],) if hotkey_ok(cfg['stop_hotkey']) else ()}
        return report.settings_text(cfg, keys, choices).replace('\n', ', ')

    def run_settings(self):
        line = self.settings_line(('source', 'mode', 'runs', 'max_minutes', 'buy_energy_with_leif', 'max_leif',
                                   'battle_timeout_min', 'auto_always_on', 'tap_delay', 'tap_offset', 'auto_restore',
                                   'pin_game', 'tracker', 'stop_hotkey', 'sound'))
        return line.replace(': ', '=')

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

    @staticmethod
    def read_number(var, low, allow_empty=False):
        text = var.get().strip().replace(',', '.')
        if allow_empty and not text:
            return 0
        try:
            value = float(text)
        except ValueError:
            return None
        return value if value >= low else None

    def save_settings(self, quiet=False):
        checks = ((self.runs_var, self.runs_entry, 0, True, 'runs', int),
                  (self.timeout_var, self.timeout_entry, 1, False, 'battle_timeout_min', float),
                  (self.minutes_var, self.minutes_entry, 0, True, 'max_minutes', float),
                  (self.leif_var, self.leif_entry, 0, True, 'max_leif', int))
        ok = True
        for var, entry, low, empty, attr, cast in checks:
            value = self.read_number(var, low, empty)
            if value is None:
                if not quiet and not (attr == 'max_leif' and not self.cfg.buy_energy_with_leif):
                    entry.config(style='Bad.TEntry')
                    ok = False
                continue
            setattr(self.cfg, attr, cast(value))
        if not ok:
            return False
        self.cfg.source = self.source_var.get()
        self.cfg.mode = self.mode_var.get()
        self.cfg.adb_serial = self.adb_var.get().strip()
        self.cfg.emulator_choice = list(self.emu.emulator_choice)
        if self.tracker:
            self.cfg.tracker_pos = [self.tracker.winfo_x(), self.tracker.winfo_y()]
        elif self.root.winfo_viewable():
            self.cfg.app_pos = [self.root.winfo_x(), self.root.winfo_y()]
        self.cfg.save()
        return True

    def check_admin(self):
        return check_steam_admin(
            self.root, self.window, self.cfg.language, hub=self.hub,
            on_decline=lambda msg: self.write(msg, 'warn'),
            on_close=self.close,
            ask=messagebox.askyesno, error=messagebox.showerror,
            title_error=t('title_error'),
            frozen_args='--run auto-repeat-battle/app.py' if os.environ.get('ARKYSUITE_DATA') else None,
        )

    def show_other_tool(self):
        messagebox.showerror(t('title_error'), t('err_other_tool', name=hub_link.other_tool(self.hub, self.cfg.language)),
                             parent=self.root)

    def ready_window(self):
        if self.hub and self.hub.blocked:
            self.show_other_tool()
            return False
        if not self.find_window():
            messagebox.showerror(t('title_error'), t(self.emu.not_found_error_key()), parent=self.root)
            return False
        if self.emulator_mode():
            return self.emu.ready_emulator()
        if not self.check_admin():
            return False
        return self.ensure_game_size()

    def start(self):
        if not self.save_settings():
            return
        if not self.ready_window():
            return
        with hub_link.TapRight() as right:
            if right:
                self.begin_run(right)
            else:
                self.show_other_tool()

    def begin_run(self, right):
        if self.cfg.pin_game:
            self.pin_game(True)
        self.emu.remember_devices()
        self.clear_log()
        self.tabs.select(0)
        w, h = (self.window.size if self.emulator_mode()
                else self.window.client_size() if self.window.alive() else (0, 0))
        where = (f'{self.window.emulator} ({device_text(self.window.serial)}, {w} × {h})' if self.emulator_mode()
                 else f'Steam ({w} × {h})')
        self.write(t('log_source', where=where))
        self.bot = RepeatBot(self.window, self.cfg, on_log=self.on_log, on_update=self.on_update,
                             on_activity=usage_stats.for_run('auto-repeat-battle'),
                             on_crash=lambda e: error_reports.capture('auto-repeat-battle', type(e), e, e.__traceback__))
        run_records.start_log(self.bot.logfile, VERSION, APP_TITLE, where, self.cfg.language, self.run_settings())
        self.elapsed = 0.0
        self.forget_history_undo()
        self.set_state('running')
        self.bot.start()
        right.until(self.bot.thread)
        if self.cfg.tracker:
            self.show_tracker()

    def record(self):
        if not self.find_window():
            messagebox.showerror(t('title_error'), t(self.emu.not_found_error_key()), parent=self.root)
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
        for job in (self.bot, self.rec):
            if job:
                job.stop()
        self.set_state('stopping')

    def setup_hotkey(self, name):
        try:
            handle = Hotkey(name, lambda: self.root.after(0, self.stop))
            if self.hotkey_handle is not None:
                self.hotkey_handle.remove()
            self.hotkey_handle = handle
            return True
        except Exception as e:
            self.write(t('err_hotkey', hotkey=hotkey_text(name), err=t('hotkey_taken') if isinstance(e, HotkeyTaken) else e), 'warn')
            return False

    def stop_text(self):
        return t('btn_stop', hotkey=hotkey_text(self.cfg.stop_hotkey)) if self.hotkey_handle else t('btn_stop_plain')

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
            self.stop_btn.config(text=self.stop_text())
            if self.tracker:
                self.tr_stop.config(text=self.stop_btn.cget('text'))
            self.write(t('hotkey_set', hotkey=hotkey_text(name)))
        self.end_hotkey_capture()

    def close(self):
        """Returns False if the user chose not to close."""
        if self.state in BUSY:
            if not (self.hub and self.hub.gone) and not messagebox.askyesno(t('title_running'), t('ask_close'), parent=self.root):
                return False
            self.stop()
        self.hide_tracker()
        if self.hotkey_handle is not None:
            self.hotkey_handle.remove()
            self.hotkey_handle = None
        self.save_settings(quiet=True)
        if self.window.alive():
            self.pin_game(False)
        self.emu.close()
        self.root.destroy()


_APP = None
_LAST_ERROR = ''


@error_reports.captured_after('auto-repeat-battle')
def report_error(exc, val, tb):
    """pythonw has no console: log to logs/app_error.log. Only the first error offers a report
    (report.ask_after_error), never during a run (no window over the game); otherwise show the plain error box."""
    global _LAST_ERROR
    os.makedirs(LOGS, exist_ok=True)
    with open(os.path.join(LOGS, 'app_error.log'), 'a', encoding='utf-8') as f:
        f.write(f'--- {datetime.now():%Y-%m-%d %H:%M:%S}\n{"".join(traceback.format_exception(exc, val, tb))}')
    error = ''.join(traceback.format_exception_only(exc, val)).strip()
    _LAST_ERROR = '\n'.join([error] + [frame.rstrip() for frame in traceback.format_tb(tb)[-3:]])
    try:
        asked = _APP is not None and report.ask_after_error(_APP.root, _APP.report_ctx, _APP.skin.colors,
                                                             i18n.get_language(), error)
    except Exception:
        asked = False
    if not asked:
        messagebox.showerror(t('title_error'), f'{val!r}\n{t("err_details")}')


def single_instance(name='Local\\E7AutoRepeatBattle'):
    """Two tools on one game would mis-tap: raise the open window and return False. Found by title, not window class: the main
    title ends with the source (Steam, or Emulator in the chosen language), the tracker bar keeps the plain title."""
    titles = [APP_TITLE] + [f'{APP_TITLE} - {i18n.STRINGS[key][lang]}' for key in ('src_steam', 'src_emulator')
                            for lang in i18n.LANGUAGES]
    return hub_link.single_instance(name, titles, tk_only=False, on_fail=True) is not None


def main():
    if not single_instance():
        return
    root = EmbeddedRoot(*sys.argv[2:4]) if sys.argv[1:2] == ['--embed'] else tk.Tk()
    root.report_callback_exception = report_error
    App(root)
    root.mainloop()


if __name__ == '__main__':
    main()
