"""Giao diện Auto Labyrinth: cùng kiểu với Auto Repeat Battle / Secret Shop (ui_style.py: nút, công tắc, khung bo góc vẽ
lúc chạy; nền Sáng / Tối; cỡ / ghim cửa sổ game; nhịp / vị trí click ngẫu nhiên; thanh theo dõi thu nhỏ; âm báo; lịch
sử)."""
from __future__ import annotations

import ctypes
import os
import queue
import re
import stat
import sys
import time
import tkinter as tk
import traceback
from datetime import datetime
from tkinter import messagebox, ttk

SHARED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared')
if SHARED not in sys.path:
    sys.path.append(SHARED)

from adb_game import detect_emulators, enable_bluestacks_adb
from base_frame import BASE_H, BASE_W
from base_layout import BaseEmuWindow
from emu_source import EmulatorSource, device_text
from hotkey import Hotkey, HotkeyTaken
from hub_link import TOOL_SIZE, VERSION, EmbeddedRoot, remember_topmost, single_instance, topmost_before

import i18n
import laby
import report
from i18n import t
from laby import (DATA, DEFAULT_SIZE, LOGS, MIN_CONTENT_W, MIN_SHARP_W, WINDOW_SIZES, GameWindow, LabyrinthBot,
                  Recorder, Settings, read_history)
from laby_ui_style import (PALETTES, THEME_ICON, Expander, IconBar, Skin, Tip, apply_base_styles,
                           dark_title_bar, flash_taskbar, mix, on_screen, play_sound, slide_switch)
from ui_style import color_dropdown

APP_TITLE = 'Auto Labyrinth'
FONT = 'Segoe UI'
LOG_COLORS = {'time': 'muted', 'info': 'fg', 'win': 'accent', 'warn': 'warn', 'error': 'bad', 'done': 'ok'}
# trạng thái -> màu nhãn (chữ: 'st_' + trạng thái)
STATUS = {'idle': 'muted', 'ready': 'ok', 'running': 'ok', 'recording': 'accent', 'stopping': 'warn', 'done': 'ok',
          'stopped': 'warn', 'failed': 'bad', 'pausing': 'warn', 'paused': 'warn', 'waiting': 'warn'}
BUSY = ('running', 'recording', 'stopping')
HUB_PENDING = object()
HISTORY_COLUMNS = [('started', 'col_started', 112), ('minutes', 'col_min', 44), ('battles', 'col_battles', 52),
                   ('morale', 'col_morale', 52), ('outcome', 'col_outcome', 70)]


def duration(seconds):
    seconds = int(max(0, seconds))
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f'{h}:{m:02d}:{s:02d}' if h else f'{m}:{s:02d}'


def size_text(size):
    return f'{size[0]} × {size[1]}'


def needs_resize(cw, ch):
    """Vùng hiển thị game không đúng tỉ lệ 16:9 hoặc hẹp hơn MIN_SHARP_W."""
    return ch <= 0 or cw < MIN_SHARP_W or abs(cw / ch - 16 / 9) > 0.01


def emu_window_class():
    """Lớp điều khiển giả lập của bot (laby.EmuWindow); laby chưa có thì dùng lớp chung để giao diện vẫn mở được."""
    return getattr(laby, 'EmuWindow', BaseEmuWindow)


class App:
    def __init__(self, root):
        self.root = root
        self.hub = root if isinstance(root, EmbeddedRoot) else None
        self.closing = False
        self.syncing_pin = False
        self.hotkey_handle = None
        self.window_status = ('missing', None)
        self._action_state = None
        self.cfg = Settings.load()
        if self.hub:
            self.hub.blocked = HUB_PENDING       # đợi thông tin chạy từ cửa sổ chung, kể cả thông điệp blocked=null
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
        if tuple(self.cfg.window_size or ()) not in WINDOW_SIZES:
            self.cfg.window_size = DEFAULT_SIZE
        i18n.set_language(self.cfg.language)
        self.cfg.language = i18n.get_language()
        self._texts = []                # (widget, khoá chữ, tham số, viết hoa): đổi chữ khi đổi ngôn ngữ
        self._lockable = []             # (widget, trạng thái bình thường): khoá khi đang chạy
        self._hints = []                # chữ mờ trong ô nhập (ô Địa chỉ ADB của EmulatorSource)
        self._pinned = set()             # các cửa sổ game đã ghim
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
        self._min_size = tuple(self.skin.px(n) for n in TOOL_SIZE)
        self.style.theme_use('clam')
        self.skin.apply(PALETTES[self.cfg.theme])     # ảnh vẽ sẵn (biểu tượng ⓘ...) cần có trước khi dựng giao diện

        main = ttk.Frame(root, padding=(14, 10, 14, 12))
        main.pack(fill='both', expand=True)
        header = ttk.Frame(main)
        header.pack(fill='x', pady=(0, 8))
        self.status_label = ttk.Label(header, text='', style='muted.Pill.TLabel')
        self.status_label.pack(side='left')
        self.build_toolbar(header)

        body = ttk.Frame(main)
        body.pack(fill='both', expand=True)
        left = ttk.Frame(body)
        left.grid(row=0, column=0, sticky='nsew')
        self.divider = tk.Frame(body, width=1, bd=0, highlightthickness=0)
        self.divider.grid(row=0, column=1, sticky='ns', padx=14)
        right = ttk.Frame(body)
        right.grid(row=0, column=2, sticky='nsew')
        body.columnconfigure(0, minsize=self.skin.px(280))
        body.columnconfigure(2, weight=1)
        body.rowconfigure(0, weight=1)

        # ---------------- Cột trái: cài đặt
        # Game: chọn Steam / Giả lập (shared/emu_source.py), cùng cách với Auto Repeat Battle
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
        _, sec = self.section(left, 'sec_game')
        self.emu.build_game_card(sec)
        self.source_var, self.win_label, self.find_btn = self.emu.source_var, self.emu.win_label, self.emu.find_btn
        self.device_box, self.adb_var = self.emu.device_box, self.emu.adb_var

        # Bản đầu chỉ có một tuyến cố định: một dòng chữ thay cho ô chọn mê cung / ô "Theo tuyến hướng dẫn"; nhãn trạng
        # thái nhỏ "Đang phát triển" cạnh tiêu đề thẻ (UX.md §5 nhãn trạng thái, không phải chip bấm được)
        head, sec = self.section(left, 'sec_explore')
        self.help_button(head, 'title_explore_help', 'msg_explore_help')
        self._tr(ttk.Label(head, style='Wip.TLabel'), 'wip_label').pack(side='left', padx=(8, 0))
        self._tr(ttk.Label(sec, style='Card.TLabel', wraplength=self.skin.px(255), justify='left'),
                 'route_scope').pack(anchor='w', pady=(0, 4))
        grid = ttk.Frame(sec, style='CardInner.TFrame')
        grid.pack(fill='x')
        self.timeout_var, self.timeout_entry = self.number_row(grid, 'lbl_timeout',
                                                               f'{self.cfg.battle_timeout_min:g}', 0, decimal=True)
        self.build_camp_row(grid)

        _, sec = self.section(left, 'sec_options')
        self.add_switch(sec, 'opt_tracker', 'tracker', lock=False)
        self.advanced = Expander(sec, self.skin, on_toggle=lambda _: self.fit_window())
        self._tr(self.advanced.label, 'adv_title')
        adv = self.advanced.body
        # Khung riêng cho từng nguồn (Giả lập: ô Địa chỉ ADB); cỡ cửa sổ game chỉ có ở Steam.
        # Cùng bố cục Steam với Auto Repeat Battle / Idle Forge: chữ bên trái, ô chọn và nút Đổi bên phải.
        self.steam_adv, self.emu_adv, _ = self.emu.build_adv_frames(adv)
        row = ttk.Frame(self.steam_adv, style='CardInner.TFrame')
        row.pack(fill='x')
        self._tr(ttk.Label(row, style='Card.TLabel'), 'size_label').pack(side='left', padx=(0, 6))
        self.apply_btn = self._tr(ttk.Button(row, command=self.apply_window_size, style='Card.TButton'), 'btn_set_size')
        self.apply_btn.pack(side='right')
        self.apply_tip = Tip(self.apply_btn, t('tip_set_size'))
        self.size_box = ttk.Combobox(row, state='readonly', width=11, values=[size_text(s) for s in WINDOW_SIZES],
                                     style='Card.TCombobox')
        self.size_box.current(WINDOW_SIZES.index(tuple(self.cfg.window_size)))
        self.size_box.bind('<<ComboboxSelected>>', lambda e: self.on_size_selected())
        self.size_box.pack(side='right', padx=(0, 6))
        self._lockable.append((self.size_box, 'readonly'))
        self.add_switch(adv, 'opt_tap_delay', 'tap_delay', pady=2)
        self.add_switch(adv, 'opt_tap_offset', 'tap_offset', pady=2)
        row = ttk.Frame(adv, style='CardInner.TFrame')
        if not self.hub:
            row.pack(fill='x', pady=(6, 0))
        self._tr(ttk.Label(row, style='Card.TLabel'), 'lang_label').pack(side='left')
        self.lang_box = ttk.Combobox(row, state='readonly', width=11, values=list(i18n.LANGUAGES.values()),
                                     style='Card.TCombobox')
        self.lang_box.current(list(i18n.LANGUAGES).index(self.cfg.language))
        self.lang_box.bind('<<ComboboxSelected>>', lambda e: self.change_language())
        self.lang_box.pack(side='right')

        bottom = ttk.Frame(left)
        bottom.pack(side='bottom', fill='x', pady=(4, 0))
        # Đặt lý do trên một hàng riêng; khi trạng thái đổi, hàng nút không đổi chỗ.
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

        # ---------------- Cột phải: theo dõi
        cards = ttk.Frame(right)
        cards.pack(fill='x')
        self.card_values = {}
        for i, key in enumerate(('battles', 'morale', 'time')):
            card = ttk.Frame(cards, style='Card.TFrame', padding=(9, 5, 6, 6))
            card.grid(row=0, column=i, sticky='nsew', padx=(0 if i == 0 else 6, 0))
            cards.columnconfigure(i, weight=1, uniform='card')
            self._tr(ttk.Label(card, style='CardTitle.TLabel'), 'card_' + key).pack(anchor='w')
            self.card_values[key] = ttk.Label(card, text='-', style='CardValue.TLabel')
            self.card_values[key].pack(anchor='w')
        # Morale có thể tăng sau khi cắm trại; đó không phải tiến độ hoàn thành. Chỉ hiện trong thẻ Morale.
        self.progress_label = ttk.Label(right, style='Muted.TLabel', wraplength=300, justify='left')
        right.bind('<Configure>', lambda e: self.progress_label.config(wraplength=max(200, e.width)))
        self.progress_label.pack(anchor='w', pady=(8, 0))

        self.tabs = ttk.Notebook(right)
        self.tabs.pack(fill='both', expand=True, pady=(8, 0))
        tab = ttk.Frame(self.tabs)
        self.tabs.add(tab)
        log_bottom = ttk.Frame(tab, padding=(6, 4))
        log_bottom.pack(side='bottom', fill='x')
        self.log_copied_label = ttk.Label(log_bottom, style='Muted.TLabel')
        self.log_copied_label.pack(side='left')
        log_actions = ttk.Frame(log_bottom)
        log_actions.pack(side='right')
        self.copy_log_btn = self._tr(ttk.Button(log_actions, command=self.copy_log), 'btn_copy_log')
        self.copy_log_btn.pack(side='left')
        self.clear_log_btn = self._tr(ttk.Button(log_actions, command=self.clear_log), 'btn_clear_log')
        self.clear_log_btn.pack(side='left', padx=(6, 0))
        self.log_box = tk.Text(tab, height=12, width=48, state='disabled', font=(FONT, 9), relief='flat',
                               borderwidth=0, highlightthickness=0, wrap='word', padx=6, pady=4, spacing1=1)
        scroll = ttk.Scrollbar(tab, orient='vertical', command=self.log_box.yview)
        self.log_box.config(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.log_box.pack(side='left', fill='both', expand=True)
        tab = ttk.Frame(self.tabs)
        self.tabs.add(tab)
        bottom = ttk.Frame(tab, padding=(6, 4))
        bottom.pack(side='bottom', fill='x')
        self._tr(ttk.Button(bottom, command=self.open_logs), 'btn_open_logs').pack(side='right')
        self.history_reason = ttk.Label(bottom, text='', style='Muted.TLabel', wraplength=280, justify='left')
        self.history_reason.pack(side='left', fill='x', expand=True)
        self.history_totals = ttk.Label(tab, text='', style='Muted.TLabel', padding=(6, 4, 6, 4))
        self.history_totals.pack(side='top', fill='x')
        self.history = ttk.Treeview(tab, columns=[c for c, _, _ in HISTORY_COLUMNS], show='headings', height=9,
                                    selectmode='browse')
        for name, _, width in HISTORY_COLUMNS:
            self.history.column(name, width=width, minwidth=width, anchor='w' if name in ('started', 'outcome')
                                else 'e', stretch=name == 'started')
        self.history_scroll = ttk.Scrollbar(tab, orient='vertical', command=self.history.yview)
        self.history.config(yscrollcommand=self.history_scroll.set)
        self.history_scroll.pack(side='right', fill='y')
        self.history.pack(side='left', fill='both', expand=True)
        self.history.bind('<<TreeviewSelect>>', lambda e: self.show_history_reason())
        self.history_empty = self._tr(ttk.Label(tab, style='Empty.TLabel'), 'hist_empty')

        self.apply_theme()
        self.retranslate()
        self.update_camp_row()
        self.emu.show_source()
        if self.hub:
            self.paint_window_status()
            root.after(50, self.wait_for_hub)       # chưa tìm game khi cửa sổ chung chưa cho biết tool nào đang chạy
        else:
            self.find_game()
        self.load_history()
        self.render()
        self.write(t('hint'), 'info', stamp=False)
        self._showing_hint = True
        try:
            self.hotkey_handle = Hotkey(self.cfg.stop_hotkey, lambda: self.msgs.put(('stop', None, None)))
        except (OSError, ValueError) as e:
            self.write(t('err_hotkey', key=self.cfg.stop_hotkey, err=t('hotkey_taken') if isinstance(e, HotkeyTaken) else e), 'warn')
        self.render()
        self.advanced.toggle()     # đo cả khi mục Nâng cao mở để cỡ không nhảy khi gập hay mở lại
        self.advanced.toggle()
        if self.hub:
            self.hub.report(sound=bool(self.cfg.sound), pin_game=bool(self.cfg.pin_game))
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.after(100, self.pump)
        root.after(2000, self.watch_window)

    # ------------------------------------------------------------ dựng giao diện
    def build_toolbar(self, parent):
        self.bar = IconBar(parent, self.skin, {'sound': lambda: self.set_pref('sound', not self.cfg.sound),
                                              'pin': lambda: self.set_pref('pin_game', not self.cfg.pin_game),
                                              'size': self.show_tracker, 'theme': self.toggle_theme},
                           dict.fromkeys(IconBar.ORDER, ''), lang=i18n.get_language, report=self.open_report)
        self.bar.frame.pack(side='right')
        for button in self.bar.buttons.values():
            button.configure(takefocus=True)

    def _tr(self, widget, key, upper=False, **kw):
        """Đặt chữ theo ngôn ngữ hiện tại và ghi nhớ để đổi khi đổi ngôn ngữ."""
        self._texts.append((widget, key, kw, upper))
        text = t(key, **kw)
        widget.config(text=text.upper() if upper else text)
        return widget

    def section(self, parent, key):
        """Một mục ở cột trái: khung bo góc gồm tiêu đề chữ hoa nhỏ + nội dung. Trả về (hàng tiêu đề, khung nội dung)."""
        frame = ttk.Frame(parent, style='Card.TFrame', padding=(12, 8, 12, 10))
        frame.pack(fill='x', pady=(0, 8))
        head = ttk.Frame(frame, style='CardInner.TFrame')
        head.pack(fill='x')
        self._tr(ttk.Label(head, style='Section.TLabel'), key, upper=True).pack(side='left')
        content = ttk.Frame(frame, style='CardInner.TFrame')
        content.pack(fill='x', pady=(4, 0))
        return head, content

    def help_button(self, head, title, message):
        """Biểu tượng ⓘ nhỏ cạnh tiêu đề mục: xám nhạt, rê chuột thì màu nhấn + con trỏ bàn tay, bấm để xem giải thích."""
        icon = ttk.Label(head, image=self.skin.images['info'], style='Card.TLabel', cursor='hand2')
        icon.pack(side='left', padx=(5, 0))
        icon.bind('<Enter>', lambda e: icon.config(image=self.skin.images['info_hover']))
        icon.bind('<Leave>', lambda e: icon.config(image=self.skin.images['info']))
        icon.bind('<Button-1>', lambda e: messagebox.showinfo(t(title), t(message), parent=self.root))

    def build_camp_row(self, parent):
        # Dùng cùng cột với ô giới hạn thời gian ngay phía trên.
        parent.rowconfigure(1, pad=6)
        toggle = ttk.Frame(parent, style='CardInner.TFrame')
        toggle.grid(row=1, column=0, sticky='w', padx=(0, 6))
        self.camp_var = self.add_switch(toggle, 'opt_camp', 'camp', command=self.update_camp_row)
        self.camp_morale_var, self.camp_entry = self.number_row(parent, None, self.cfg.camp_morale, 1, signed=True)

    def number_row(self, parent, key, value, row, decimal=False, signed=False):
        if key is not None:
            if parent.grid_size() == (0, 0):
                parent.columnconfigure(0, weight=1)
            self._tr(ttk.Label(parent, style='Card.TLabel'), key).grid(row=row, column=0, sticky='w', padx=(0, 10),
                                                                       pady=1)
        var = tk.StringVar(value=str(value))
        # chỉ gõ / dán được chữ số (ô phút: thêm một dấu . hoặc , thập phân); chữ cái, dấu trừ bị chặn ngay khi gõ
        pattern = r'\d*([.,]\d*)?' if decimal else r'-?\d*' if signed else r'\d*'
        entry = ttk.Entry(parent, textvariable=var, width=7, justify='right', validate='key',
                          validatecommand=(parent.register(lambda text: re.fullmatch(pattern, text) is not None), '%P'))
        entry.grid(row=row, column=1, sticky='e', pady=1)
        var.trace_add('write', lambda *a: entry.config(style='TEntry'))     # sửa ô bị tô đỏ -> hết đỏ
        self._lockable.append((entry, 'normal'))
        return var, entry

    def add_switch(self, parent, key, attr, lock=True, command=None, pady=0, **kw):
        """Công tắc gạt gắn với self.cfg.<attr>: bật / tắt là lưu ngay; `lock`: khoá khi đang chạy. Trả về biến."""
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

    # ------------------------------------------------------------ ngôn ngữ / màu nền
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
        for widget, key, kw, upper in self._texts:
            text = t(key, **kw)
            widget.config(text=text.upper() if upper else text)
        self.apply_tip.text = t('tip_set_size')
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
        self.set_theme('dark' if self.cfg.theme == 'light' else 'light')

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
        s.configure('Muted.TLabel', foreground=c['muted'])
        # nhãn trạng thái thụ động cạnh tiêu đề thẻ: chữ nhỏ màu cảnh báo, không nền (7,1:1 nền sáng, 7,3:1 nền tối)
        s.configure('Wip.TLabel', background=c['card'], foreground=c['warn'], font=(FONT, 8))
        s.configure('Help.TLabel', background=c['card'], foreground=c['accent'], font=(FONT, 9, 'underline'))
        s.configure('Section.TLabel', background=c['card'], foreground=mix(c['fg'], c['muted'], 0.35),
                    font=(FONT + ' Semibold', 9))
        s.configure('CardTitle.TLabel', background=c['card'], foreground=c['muted'], font=(FONT, 8))
        s.configure('CardValue.TLabel', background=c['card'], foreground=c['fg'], font=(FONT + ' Semibold', 14))
        for kind, color in (('Accent', 'gold_fg'), ('Danger', 'accent_fg')):
            s.configure(f'{kind}.TButton', foreground=c[color], padding=(16, 2), font=(FONT + ' Semibold', 9))
            s.map(f'{kind}.TButton', foreground=[('disabled', c['disabled'])])
            s.configure(f'Big.{kind}.TButton', padding=(6, 5), font=(FONT + ' Semibold', 10))
        s.configure('Big.TButton', padding=(6, 5), font=(FONT, 10))
        s.map('TEntry', foreground=[('disabled', c['muted'])])
        s.configure('TCheckbutton', background=c['card'], foreground=c['fg'], focuscolor=c['card'], padding=(0, 2))
        s.map('TCheckbutton', background=[('active', c['card'])], foreground=[('disabled', c['disabled'])])
        s.configure('TCombobox', background=c['bg'], foreground=c['fg'], padding=(6, 1))
        s.map('TCombobox', foreground=[('readonly', c['fg'])], selectbackground=[('readonly', c['panel'])],
              selectforeground=[('readonly', c['fg'])])
        s.configure('TNotebook', background=c['bg'], bordercolor=c['border'], tabmargins=(0, 0, 0, 0))
        s.configure('TNotebook.Tab', background=c['bg'], foreground=c['muted'], padding=(12, 3, 12, 5))
        s.map('TNotebook.Tab', foreground=[('selected', c['fg']), ('active', c['fg'])],
              padding=[('selected', s.lookup('TNotebook.Tab', 'padding'))])
        s.configure('Treeview', background=c['panel'], fieldbackground=c['panel'], foreground=c['fg'],
                    bordercolor=c['panel'], lightcolor=c['panel'], darkcolor=c['panel'], rowheight=20)
        s.map('Treeview', background=[('selected', c['accent'])], foreground=[('selected', c['accent_fg'])])
        s.configure('Treeview.Heading', background=c['bg'], foreground=c['muted'], bordercolor=c['border'],
                    lightcolor=c['bg'], darkcolor=c['bg'], relief='flat', font=(FONT, 8))
        s.map('Treeview.Heading', background=[('active', c['hover'])])
        s.configure('Empty.TLabel', background=c['panel'], foreground=c['muted'])
        s.configure('TScrollbar', background=c['panel'], troughcolor=c['panel'], bordercolor=c['panel'],
                    lightcolor=c['panel'], darkcolor=c['panel'])
        self.root.configure(bg=c['bg'])
        self.divider.configure(bg=mix(c['bg'], c['border'], 0.5))
        self.log_box.config(bg=c['panel'], fg=c['fg'], insertbackground=c['fg'],
                            selectbackground=c['accent'], selectforeground=c['accent_fg'])
        for tag, key in LOG_COLORS.items():
            self.log_box.tag_configure(tag, foreground=c[key])
        for box in (self.size_box, self.lang_box, self.device_box):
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

    # ------------------------------------------------------------ cửa sổ game / giả lập
    @property
    def window(self):
        """Cửa sổ Steam hoặc máy giả lập đang chọn (EmulatorSource giữ)."""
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
            self.find_game()                   # chỉ cập nhật tình trạng, không đổi cỡ hay ghim

    def find_game(self):
        """Lúc mở tool / sau khi cửa sổ chung trả lời: Steam tìm ngay, Giả lập tìm ở luồng nền."""
        if self.closing or self.state in BUSY:
            return
        if self.hub and self.hub.blocked is HUB_PENDING:
            self.paint_window_status()
            return
        self.emu.find_game(then=self.render)

    def find_window(self):
        """Tìm game ngay (Steam: cửa sổ; Giả lập: máy qua ADB) và cập nhật dòng trạng thái."""
        if self.closing or self.state in BUSY:                 # không đổi HWND mà luồng đang sử dụng
            return False
        if self.hub and self.hub.blocked is HUB_PENDING:
            self.paint_window_status()
            return False
        found = self.emu.find_window()      # Steam: gọi show_steam_status; Giả lập: dòng trạng thái của EmulatorSource
        self.render()
        return found

    def emulator_status(self):
        """Tình trạng máy giả lập cho nút Bắt đầu: đã tìm thấy = sẵn sàng (tỉ lệ màn hình kiểm lúc bấm Bắt đầu)."""
        if self.emu.searching or not self.emu.window_found:
            return 'missing', None
        return 'ready', tuple(self.emu.window_size)

    def show_steam_status(self):
        """EmulatorSource gọi sau mỗi lần tìm cửa sổ Steam."""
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
        if self.state not in BUSY and not self.emulator_mode():     # giả lập: chỉ tìm khi bấm Tìm lại / Bắt đầu
            self.find_window()
        self.root.after(2000, self.watch_window)

    def on_size_selected(self):
        self.size_box.selection_clear()
        self.cfg.window_size = WINDOW_SIZES[self.size_box.current()]
        self.save_settings(quiet=True)

    def apply_window_size(self):
        if self.state in BUSY or not self.hub_allows_game_action():
            return False
        if not self.window.alive() and not self.find_window():
            messagebox.showerror(t('title_error'), t('err_no_window'), parent=self.root)
            return False
        w, h = WINDOW_SIZES[self.size_box.current()]
        error = self.window.set_client_size(w, h)
        self.find_window()
        if error:
            cw, ch = self.window.client_size()
            messagebox.showerror(t('title_error'), t(error, w=w, h=h, cw=cw, ch=ch), parent=self.root)
            return False
        self.write(t('size_applied', w=w, h=h))
        return True

    def ensure_game_size(self):
        """Trước khi chạy: cửa sổ game không đúng 16:9 hoặc hẹp hơn MIN_SHARP_W thì tự đổi về cỡ đang chọn (màn hình nhỏ:
        cỡ 16:9 lớn nhất vừa màn hình). Không đổi được mà ảnh vẫn đủ lớn thì chạy tiếp kèm cảnh báo."""
        if self.window.minimized():
            self.window.restore_no_focus()
        cw, ch = self.window.client_size()
        if not needs_resize(cw, ch):
            return True
        w, h = WINDOW_SIZES[self.size_box.current()]
        error = self.window.set_client_size(w, h, shrink=True)
        self.find_window()
        nw, nh = self.window.client_size()
        if not error:
            self.write(t('size_auto', cw=cw, ch=ch, w=nw, h=nh))
            return True
        reason = t(error, w=w, h=h, cw=nw, ch=nh)
        if self.window.content_width() >= MIN_CONTENT_W:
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
        """Ghim cửa sổ game; bỏ ghim = trả về đúng trạng thái trước khi tool ghim lần đầu."""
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

    # ------------------------------------------------------------ báo lỗi (shared/report.py)
    def open_report(self, kind):
        """Chỉ mở hộp xem trước chung. Nhật ký không đi kèm trừ khi người dùng chọn Tạo file."""
        if kind not in ('bug', 'idea'):
            return None
        ctx = {'tool': APP_TITLE, 'key': 'auto-labyrinth', 'version': VERSION, 'data': DATA,
               'details': self.report_details, 'make_file': self.report_files, 'pictures': None,
               'busy': lambda: self.state in BUSY}
        return report.open_report(self.root, kind, ctx, self.skin.colors, i18n.get_language())

    def report_details(self):
        """Chỉ trạng thái đã biết, không chụp hay tìm lại cửa sổ game, không đưa dữ liệu người chơi vào biểu mẫu."""
        status, size = self.window_status
        window = f'{size[0]}x{size[1]} ({status})' if size else status
        if self.emulator_mode():
            w = self.emu.emu_window
            client = f'Epic Seven (emulator: {w.emulator or "not connected"}, {device_text(w.serial)})'
        else:
            client = 'Epic Seven (Steam)'
        return [(label, self.emu.hide_devices(str(value))) for label, value in
                (('Game client', client), ('Game window', window), ('Run state', self.state))]

    @staticmethod
    def report_files(_pictures):
        """Tối đa ba nhật ký gần nhất và log lỗi giao diện; report.py che thông tin rồi mới ghi ZIP."""
        runs, errors = [], []
        try:
            folder = os.lstat(LOGS)
            if not stat.S_ISDIR(folder.st_mode) or getattr(folder, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                return []
            with os.scandir(LOGS) as entries:
                for entry in entries:
                    name = entry.name
                    if name != 'app_error.log' and not re.fullmatch(r'run_[0-9]{8}_[0-9]{6}[.]log', name):
                        continue
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if not stat.S_ISREG(info.st_mode) or (
                        getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                    ):
                        continue
                    files = errors if name == 'app_error.log' else runs
                    files.append((f'logs/{name}', entry.path, True))
        except OSError:
            return []
        return sorted(runs)[-3:] + errors

    # ------------------------------------------------------------ nhật ký / trạng thái
    def on_log(self, msg, level='info'):
        self.msgs.put(('log', msg, level))

    def on_update(self, bot):
        self.msgs.put(('update', None, None))

    def write(self, msg, level='info', stamp=True):
        """Một dòng nhật ký: giờ màu xám, nội dung tô màu theo loại. Dòng của bot đã có giờ ở đầu."""
        at_end = self.log_box.yview()[1] >= 0.999       # đang kéo lên đọc dòng cũ thì không giật về cuối
        self.log_box.configure(state='normal')
        if stamp:
            self._showing_hint = False
            has_time = len(msg) > 8 and msg[2] == ':' and msg[5] == ':'
            stamp_text, msg = (msg[:8], msg[9:]) if has_time else (f'{datetime.now():%H:%M:%S}', msg)
            self.log_box.insert('end', stamp_text + '  ', 'time')
        self.log_box.insert('end', msg + '\n', level if level in LOG_COLORS else 'info')
        if at_end:
            self.log_box.see('end')
        self.log_box.configure(state='disabled')

    def copy_log(self):
        text = self.log_box.get('1.0', 'end-1c').strip()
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
        """Xóa phần đang hiển thị, không xóa nhật ký hay lịch sử lưu trên đĩa."""
        self._showing_hint = False
        self.log_box.configure(state='normal')
        self.log_box.delete('1.0', 'end')
        self.log_box.configure(state='disabled')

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
            self.stop_btn.grid(row=0, column=1, sticky='ew', padx=(6, 0))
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
        self.apply_btn.configure(state=launch_state)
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
        for widget, normal in self._lockable:
            widget.config(state='disabled' if busy else normal)
        self.update_camp_row()
        self.emu.update_device_box()        # ô chọn máy: khoá khi đang chạy, không có máy thì vẫn tắt
        if self.tracker:
            self.tr_stop.config(state=self.stop_btn.cget('state'))
            self.tr_pause.config(state=self.pause_btn.cget('state'))

    def finish(self, outcome):
        self.set_state(outcome)
        self.hide_tracker()
        self.load_history()
        if self.cfg.sound and outcome in ('done', 'failed'):
            play_sound(outcome == 'done')
        if not self.hub and outcome in ('done', 'failed'):
            flash_taskbar(ctypes.windll.user32.GetAncestor(self.root.winfo_id(), 2))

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
        label = t('st_' + shown)
        if self.hub:
            self.hub.report(status=[STATUS[shown], label],
                            busy=bool(self.bot and self.bot.thread and self.bot.thread.is_alive()))
        status = f'●  {label}'
        self.status_label.config(text=status, style=f'{STATUS[shown]}.Pill.TLabel')
        pausing = bool(bot and bot.pause_requested and self.state == 'running')
        self.pause_btn.config(text=t('btn_resume' if pausing else 'btn_pause'))
        stop_text = t('btn_stop', hotkey=self.cfg.stop_hotkey.upper()) if self.hotkey_handle else t('btn_stop_only')
        self.stop_btn.configure(text=stop_text)
        if self.tracker:
            self.tr_stop.configure(text=stop_text)
            self.tr_pause.configure(image=self.skin.bar_image('play' if pausing else 'pause'))
            self.tr_pause_tip.text = t('tip_resume' if pausing else 'tip_pause')
            self.tr_expand_tip.text = t('tip_expand')
        if self.rec is not None and self.state in ('recording', 'stopping'):
            self.progress_label.configure(text=t('reason_rec') if self.state == 'recording' else '')
            return
        if not bot:
            return
        running = self.state in ('running', 'stopping')
        if running:
            self.elapsed = bot.elapsed()           # không tính lúc tạm dừng
        morale = '-' if bot.morale is None else str(bot.morale)
        self.card_values['battles'].config(text=str(bot.battles))
        self.card_values['morale'].config(text=morale)
        self.card_values['time'].config(text=duration(self.elapsed))
        if running:
            self.progress_label.config(text=t('exiting') if bot.exiting else t('exploring', steps=bot.steps))
        else:      # lý do dừng, bỏ phần " Image: <đường dẫn>" (đường dẫn đầy đủ vẫn có trong nhật ký)
            marker = t('image', path='').rstrip()
            self.progress_label.config(text=(bot.result or '').split(marker)[0])
        if self.tracker:
            self.tr_status.config(text=status, style=f'{STATUS[shown]}.Pill.TLabel')
            self.tr_battles.config(text=f'{t("card_battles")} {bot.battles}')
            self.tr_morale.config(text=f'{t("card_morale")} {morale}')
            self.tr_time.config(text=duration(self.elapsed))

    # ------------------------------------------------------------ thanh theo dõi thu nhỏ
    def show_tracker(self):
        """Ẩn cửa sổ chính, hiện thanh nhỏ luôn nằm trên cùng (trận, morale, thời gian, nút Dừng)."""
        if self.tracker or self.state not in ('running', 'stopping'):
            return
        self.cfg.app_pos = [self.root.winfo_x(), self.root.winfo_y()]
        tr = tk.Toplevel(self.root)
        tr.title(APP_TITLE)
        tr.resizable(False, False)
        tr.attributes('-topmost', True)
        # cửa sổ thường (không phải toolwindow): có nút thu nhỏ + có trên taskbar để mở lại sau khi thu nhỏ
        frame = ttk.Frame(tr, padding=(10, 6))
        frame.pack(fill='both', expand=True)
        self.tr_status = ttk.Label(frame, text='', style='muted.Pill.TLabel')
        self.tr_status.pack(side='left', padx=(0, 8))
        self.tr_battles = ttk.Label(frame, text='')
        self.tr_battles.pack(side='left', padx=(0, 10))
        self.tr_morale = ttk.Label(frame, text='', style='Muted.TLabel')
        self.tr_morale.pack(side='left', padx=(0, 10))
        self.tr_time = ttk.Label(frame, text='', style='Muted.TLabel')
        self.tr_time.pack(side='left', padx=(0, 10))
        expand = ttk.Button(frame, image=self.skin.bar_image('expand'), style='Icon.TButton', command=self.hide_tracker)
        expand.pack(side='right', fill='y')
        self.tr_expand_tip = Tip(expand, t('tip_expand'))
        stop_text = t('btn_stop', hotkey=self.cfg.stop_hotkey.upper()) if self.hotkey_handle else t('btn_stop_only')
        self.tr_stop = ttk.Button(frame, text=stop_text, command=self.stop,
                                  style='Danger.TButton', state=self.stop_btn.cget('state'))
        self.tr_stop.pack(side='right', padx=(0, 6))
        self.tr_pause = ttk.Button(frame, image=self.skin.bar_image('pause'), style='Icon.TButton',
                                    command=self.toggle_pause, state=self.pause_btn.cget('state'))
        self.tr_pause.pack(side='right', fill='y', padx=(0, 6))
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
        """Đóng thanh theo dõi, hiện lại cửa sổ chính (tool vẫn chạy nếu chưa dừng)."""
        if not self.tracker:
            return
        self.cfg.tracker_pos = [self.tracker.winfo_x(), self.tracker.winfo_y()]
        self.tracker.destroy()
        self.tracker = None
        self.root.deiconify()
        self.root.lift()

    # ------------------------------------------------------------ lịch sử
    def load_history(self):
        self.history.delete(*self.history.get_children())
        self.history_reasons = {}
        rows = read_history(limit=None)      # 200 lượt mới nhất trong bảng, tất cả trong dải tổng
        for row in rows[:200]:
            outcome = row.get('outcome', '')
            iid = self.history.insert('', 'end', values=(
                row.get('started', '')[:16], row.get('minutes', ''), row.get('battles', ''),
                row.get('morale', ''), t('out_' + outcome) if outcome in ('done', 'stopped', 'failed') else outcome))
            self.history_reasons[iid] = row.get('result', '')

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

    def show_history_reason(self):
        selected = self.history.selection()
        if selected:
            text = self.history_reasons.get(selected[0], '')
        else:
            text = t('hist_pick') if self.history_reasons else ''
        self.history_reason.config(text=text)

    def open_logs(self):
        os.makedirs(LOGS, exist_ok=True)
        os.startfile(LOGS)

    # ------------------------------------------------------------ thao tác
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

    def save_settings(self, quiet=False):
        """Đọc các ô nhập vào self.cfg rồi lưu. quiet=False: ô sai bị tô đỏ và trả về False (không lưu)."""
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
            msg = t('err_wait_hub')
        else:
            msg = t('err_other_tool', name=self.hub.blocked)
        messagebox.showerror(t('title_error'), msg, parent=self.root)
        return False

    def ready_window(self):
        """Trước khi chạy: tìm game; Giả lập thì game phải đang mở và màn hình 16:9, Steam thì tự đổi cỡ khi cần."""
        if not self.find_window():
            messagebox.showerror('Epic Seven', t(self.emu.not_found_error_key()), parent=self.root)
            return False
        if self.emulator_mode():
            if not hasattr(laby, 'EmuWindow'):      # bot chưa có đường giả lập: không chạy bot Steam trên giả lập
                messagebox.showerror(t('title_error'), t('err_emu_unsupported'), parent=self.root)
                return False
            return self.emu.ready_emulator()
        return self.ensure_game_size()

    def start(self):
        if self.closing or self.state in BUSY or not self.hub_allows_game_action():
            return
        if not self.save_settings():
            return
        if not self.ready_window():
            return
        if self.cfg.pin_game:
            self.pin_game(True)                 # game mở lại sau khi tool ghim thì cửa sổ mới chưa được ghim
        self.emu.remember_devices()
        self.log_box.configure(state='normal')
        self.log_box.delete('1.0', 'end')
        self.log_box.configure(state='disabled')
        self.tabs.select(0)
        w, h = self.window.size if self.emulator_mode() else self.window.client_size()
        where = (f'{self.window.emulator} ({device_text(self.window.serial)}, {w} × {h})' if self.emulator_mode()
                 else f'Steam ({w} × {h})')
        self.write(t('log_source', where=where))
        self.bot = LabyrinthBot(self.window, self.cfg, on_log=self.on_log, on_update=self.on_update)
        self.elapsed = 0.0
        self.set_state('running')
        if self.hub:
            self.hub.report(busy=True)
        self.bot.start()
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
        """Tạm dừng ở điểm an toàn kế tiếp / chạy tiếp."""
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
            return                             # pump đợi luồng dừng, để nhả nút di chuyển và ghi lịch sử
        self.finish_close()

    def finish_close(self):
        self.hide_tracker()
        if self.hotkey_handle:
            self.hotkey_handle.remove()
            self.hotkey_handle = None
        try:
            self.save_settings(quiet=True)
        finally:
            try:
                if self.window.alive():
                    self.pin_game(False)
            finally:
                try:
                    self.emu.close()            # đóng phiên adb shell mở sẵn của giả lập
                finally:
                    self.root.destroy()


def report_error(exc, val, tb):
    """Lỗi trong giao diện: pythonw không có console, nên ghi vào logs/app_error.log và báo bằng hộp thoại."""
    os.makedirs(LOGS, exist_ok=True)
    with open(os.path.join(LOGS, 'app_error.log'), 'a', encoding='utf-8') as f:
        f.write(f'--- {datetime.now():%Y-%m-%d %H:%M:%S}\n{"".join(traceback.format_exception(exc, val, tb))}')
    messagebox.showerror(t('title_error'), f'{val!r}\n{t("err_details")}')



def main():
    if not single_instance('Local\\E7AutoLabyrinth', APP_TITLE, tk_only=False):
        return
    root = EmbeddedRoot(*sys.argv[2:4]) if sys.argv[1:2] == ['--embed'] else tk.Tk()
    root.report_callback_exception = report_error
    App(root)
    root.mainloop()


if __name__ == '__main__':
    main()
