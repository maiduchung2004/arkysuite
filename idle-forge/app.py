"""Giao diện Artena's Idle Forge (sự kiện "Artena's Idle Forge" của Epic Seven, bản Steam hoặc giả lập Android 16:9): cùng kiểu
với Auto Repeat Battle (ui_style.py: nút, ô tích, công tắc, khung bo góc; nền Sáng / Tối; cỡ / ghim cửa sổ game; nhịp / vị trí
bấm ngẫu nhiên; thanh theo dõi thu nhỏ; âm báo; lịch sử; Báo lỗi / Góp ý; chọn Steam / Giả lập: shared/emu_source.py). Cột
trái: Game, Việc cần làm (máy chủ, mỗi việc một ô tích, ô ngưỡng bán dưới ô Bán đồ), Giới hạn, Tuỳ chọn; cột phải: số lần bán / nâng cấp / FEVER / Challenge, thời gian, Nhật ký, Lịch sử."""
from __future__ import annotations

import ctypes
import math
import os
import queue
import re
import sys
import tkinter as tk
import traceback
from dataclasses import asdict
from datetime import datetime
from tkinter import messagebox, ttk


sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared'))     # phần dùng chung của các tool
import hub_link
import i18n
import report
from adb_game import AdbGame, detect_emulators, enable_bluestacks_adb
from emu_source import EmulatorSource, device_text
from forge import (BASE_H, BASE_W, DATA, SERVERS, DEFAULT_SIZE, LOGS, MIN_CONTENT_W, TAP_DELAY, TAP_HOLD, TAP_JITTER,
                   WINDOW_SIZES, ForgeBot, GameWindow, Settings, jobs_text, read_history, screen_text)
from hotkey import Hotkey, HotkeyTaken
from hub_link import TOOL_SIZE, VERSION, EmbeddedRoot, remember_topmost, topmost_before
from i18n import t
from steam_window import needs_resize, size_text    # vùng game không 16:9 / hẹp hơn 960: cần đổi cỡ
from numfmt import NO_DATA
from ui_style import (BTN_GAP, CARD_GAP, CARD_PAD, FONT_BODY, FONT_STRONG, FONT_VALUE, INSET, LEFT_COL, MARGIN, PALETTES,
                      THEME_ICON, TILE_PAD, TITLE_GAP, Expander, IconBar, Placeholder, Skin, Tip, apply_base_styles,
                      attention, color_dropdown, dark_title_bar, flash_taskbar, info_button, mix, on_screen, play_sound,
                      slide_switch, status_text)

APP_TITLE = "Artena's Idle Forge"
FONT = 'Segoe UI'
LOG_COLORS = {'time': 'muted', 'info': 'fg', 'win': 'accent', 'warn': 'warn', 'error': 'bad', 'done': 'ok'}
# trạng thái -> màu nhãn (chữ: 'st_' + trạng thái)
STATUS = {'idle': 'muted', 'running': 'ok', 'stopping': 'warn', 'done': 'ok', 'stopped': 'muted', 'failed': 'bad',
          'pausing': 'muted', 'paused': 'muted', 'waiting': 'warn'}
BUSY = ('running', 'stopping')
DIVIDER_GAP = 16        # vạch chia hai cột cách mỗi cột ngần này (bội số 4, UX.md §5)
# ô tích việc làm: (khoá chữ, trường Settings, khoá chú thích khi rê chuột hoặc None)
TASKS = (('opt_sell', 'sell', None), ('opt_upgrade', 'upgrade', 'tip_opt_upgrade'),
         ('opt_challenge', 'challenge', 'tip_opt_challenge'), ('opt_fever', 'fever', 'tip_opt_fever'),
         ('opt_missions', 'missions', None), ('opt_requests', 'claim_requests', None))
TIP_WRAP = 250          # px ở tỉ lệ 100 % (skin.px): chú thích dài của cột trái xuống dòng, không tràn ra ngoài cửa sổ
CARDS = ('sold', 'upgrades', 'fevers', 'challenges', 'missions', 'requests')       # thẻ số ở cột phải = trường đếm của ForgeBot
HISTORY_COLUMNS = [('started', 'col_started', 104), ('minutes', 'col_min', 40), ('sold', 'col_sold', 40),
                   ('upgrades', 'col_upgrades', 56), ('fevers', 'col_fevers', 48), ('outcome', 'col_outcome', 64)]
MIN_CHECK_EVERY = 3     # giây: ô "Kiểm tra mỗi" nhỏ nhất


def duration(seconds):
    seconds = int(max(0, seconds))
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f'{h}:{m:02d}:{s:02d}' if h else f'{m}:{s:02d}'


class App:
    def __init__(self, root):
        self.root = root
        self.hub = root if isinstance(root, EmbeddedRoot) else None      # đang nằm trong cửa sổ chung Arkysuite
        if not self.hub:
            root.withdraw()             # chạy riêng: dựng xong mới hiện (không loé trắng, đổi cỡ)
        self.cfg = Settings.load()
        if self.hub:
            self.cfg.theme, self.hub.on_theme = self.hub.theme, self.set_theme
            self.cfg.language, self.hub.on_language = self.hub.language or self.cfg.language, self.set_language     # ngôn ngữ chung
            if self.hub.sound is not None:
                self.cfg.sound = self.hub.sound
            if self.hub.pin_game is not None:
                self.cfg.pin_game = self.hub.pin_game
            self.hub.on_sound = lambda v: self.set_sound(v, from_hub=True)
            self.hub.on_pin_game = lambda v: self.set_pin_game(v, from_hub=True)
            self.hub.report(sound=bool(self.cfg.sound), pin_game=bool(self.cfg.pin_game))
        if self.cfg.theme not in PALETTES:
            self.cfg.theme = 'light'
        if tuple(self.cfg.window_size or ()) not in WINDOW_SIZES:
            self.cfg.window_size = DEFAULT_SIZE
        i18n.set_language(self.cfg.language)
        self.cfg.language = i18n.get_language()
        self._texts = []                # (widget, khoá chữ, tham số): đổi chữ khi đổi ngôn ngữ
        self._lockable = []             # (widget, trạng thái bình thường): khoá khi đang chạy
        self._pinned = set()            # cửa sổ game (hwnd) tool này đã ghim
        self._hints = []                # chữ mờ "vô hạn" trong ô nhập
        self._tips = []                 # (Tip, khoá chữ): đổi chữ chú thích khi đổi ngôn ngữ
        self.bot = None
        self.state = 'idle'
        self.elapsed = 0.0
        self.tracker = None
        self._called = False            # đã gọi người dùng (attention) trong lượt bot đang chờ game được mở lại
        self._hotkey_ok = True          # đăng ký được phím dừng: nút Dừng ghi kèm phím
        self.history_reasons = {}
        self.msgs = queue.Queue()
        self.steam_window = GameWindow()
        root.title(APP_TITLE)
        root.resizable(False, False)
        if on_screen(self.cfg.app_pos):
            root.geometry(f'+{self.cfg.app_pos[0]}+{self.cfg.app_pos[1]}')
        self.style = ttk.Style(root)
        self.skin = Skin(root, self.style)
        self.style.theme_use('clam')
        self.skin.apply(PALETTES[self.cfg.theme])     # ảnh vẽ sẵn (biểu tượng ⓘ...) cần có trước khi dựng giao diện

        px = self.skin.px
        main = ttk.Frame(root, padding=self.skin.pad(MARGIN))
        main.pack(fill='both', expand=True)
        # Báo lỗi / Góp ý (shared/report.py): file báo lỗi = log của 3 lần chạy gần nhất + logs/app_error.log, không có ảnh game
        self.report_ctx = {'tool': APP_TITLE, 'key': 'idle-forge', 'version': VERSION, 'data': DATA,
                           'details': self.report_details, 'last_error': lambda: self.emu.hide_devices(_LAST_ERROR),
                           'log_tail': lambda: self.emu.hide_devices(self.log_box.get('1.0', 'end')),
                           'make_file': self.report_files, 'pictures': 'game', 'busy': lambda: self.state in BUSY,
                           'latest': report.latest_known}
        # Hàng trên: trạng thái bên trái; bên phải 4 nút (âm báo, ghim game, thanh theo dõi nhỏ, màu nền) và nhóm liên kết
        header = ttk.Frame(main)
        header.pack(fill='x', pady=(0, px(CARD_GAP)))
        self.status_label = ttk.Label(header, text='', style='muted.Pill.TLabel')
        self.status_label.pack(side='left')
        self.bar = IconBar(header, self.skin, {'sound': self.toggle_sound, 'pin': self.toggle_pin,
                                               'size': self.show_tracker, 'theme': self.toggle_theme},
                           dict.fromkeys(IconBar.ORDER, ''), lang=i18n.get_language, report=self.open_report)
        self.bar.frame.pack(side='right')

        body = ttk.Frame(main)
        body.pack(fill='both', expand=True)
        left = ttk.Frame(body)
        left.grid(row=0, column=0, sticky='nsew')
        self.divider = tk.Frame(body, width=1, bd=0, highlightthickness=0)
        self.divider.grid(row=0, column=1, sticky='ns', padx=px(DIVIDER_GAP))
        right = ttk.Frame(body)
        right.grid(row=0, column=2, sticky='nsew')
        body.columnconfigure(0, minsize=px(LEFT_COL))       # cột trái rộng như Secret Shop / Auto Repeat Battle
        body.columnconfigure(2, weight=1)
        body.rowconfigure(0, weight=1)

        # ---------------- Cột trái: cài đặt
        # Game: chọn Steam / Giả lập, trạng thái + Tìm lại (shared/emu_source.py, như Auto Repeat Battle)
        self.emu = EmulatorSource(
            root=self.root, skin=self.skin, steam_window=self.steam_window,
            base=(BASE_W, BASE_H), t=t, tr=self._tr, get_lang=i18n.get_language,
            palette=self.palette, is_bot=lambda: self.state in BUSY,
            is_pinned=lambda: self.cfg.pin_game, pinned_hwnds=self._pinned,
            pin_game=lambda on: self.pin_game(on), fit_window=self.fit_window,
            log=lambda msg, level='info': self.write(msg, level),
            save_settings=lambda: self.save_settings(quiet=True),
            on_title=self.show_title, on_steam_status=self._show_steam_status,
            lock_on_search=lambda: (self.start_btn,),
            settings_widgets=self._lockable, hints=self._hints,
            saved_source=self.cfg.source, adb_serial=self.cfg.adb_serial or '',
            emulator_choice=self.cfg.emulator_choice or (),
            adb_cls=lambda: AdbGame, detect_fn=lambda: detect_emulators(),
            enable_adb_fn=lambda: enable_bluestacks_adb(),
            ask_fn=lambda title, msg: messagebox.askokcancel(title, msg, parent=self.root),
            err_fn=lambda title, msg: messagebox.showerror(title, msg, parent=self.root))
        _, sec = self.section(left, 'sec_game')
        self.emu.build_game_card(sec)
        self.source_var, self.win_label = self.emu.source_var, self.emu.win_label
        self.device_box, self.adb_var = self.emu.device_box, self.emu.adb_var

        # Việc cần làm: hàng đầu là Máy chủ (giờ reset Request hằng ngày), rồi mỗi việc một ô tích (mặc định bật, 2 cột;
        # chỉ có tác dụng khi bấm Bắt đầu: ô tích, không phải công tắc, UX.md §1); dưới cùng: ô "Bán khi kho có (món)"
        # (trống = chỉ khi đầy)
        _, sec = self.section(left, 'sec_tasks')
        row = ttk.Frame(sec, style='CardInner.TFrame')
        row.pack(fill='x', pady=(0, px(4)))
        label = self._tr(ttk.Label(row, style='Card.TLabel'), 'lbl_server')
        label.pack(side='left', padx=(0, px(BTN_GAP)))
        self.server_box = ttk.Combobox(row, state='readonly', width=11, values=list(SERVERS), style='Card.TCombobox')
        self.server_box.current(list(SERVERS).index(self.cfg.server))
        self.server_box.bind('<<ComboboxSelected>>', lambda e: self.change_server())
        self.server_box.pack(side='right')
        self._lockable.append((self.server_box, 'readonly'))
        for w in (label, self.server_box):
            self._tips.append((Tip(w, t('tip_server'), wrap=self.skin.px(TIP_WRAP), left=True), 'tip_server'))
        self.task_vars = {}
        grid = ttk.Frame(sec, style='CardInner.TFrame')     # ô tích xếp 2 cột (như bản Android) cho cột trái đủ thấp
        grid.pack(fill='x')
        grid.columnconfigure(0, weight=1)
        for i, (key, attr, tip) in enumerate(TASKS):
            cell = ttk.Frame(grid, style='CardInner.TFrame')
            cell.grid(row=i // 2, column=i % 2, sticky='w', padx=(0, px(BTN_GAP) if i % 2 == 0 else 0))
            self.task_vars[attr] = self.add_check(cell, key, attr, tip=tip)
        row = ttk.Frame(sec, style='CardInner.TFrame')
        row.pack(fill='x', pady=(px(2), 0))
        self.sell_at_var, self.sell_at_entry = self.number_row(row, 'lbl_sell_at', self.cfg.sell_at or '', 0)
        self.sell_at_label = row.grid_slaves(row=0, column=0)[0]
        for w in (self.sell_at_label, self.sell_at_entry):
            self._tips.append((Tip(w, t('tip_sell_at'), wrap=self.skin.px(TIP_WRAP), left=True), 'tip_sell_at'))
        self.task_vars['sell'].trace_add('write', lambda *_: self.sync_sell_at())
        self.sync_sell_at()

        _, sec = self.section(left, 'sec_limits')
        self.check_var, self.check_entry = self.number_row(sec, 'lbl_check_every', f'{self.cfg.check_every:g}', 0,
                                                           decimal=True)
        self.minutes_var, self.minutes_entry = self.number_row(sec, 'lbl_max_minutes',
                                                               f'{self.cfg.max_minutes:g}' if self.cfg.max_minutes
                                                               else '', 1, decimal=True, no_limit=True)
        for w in (sec.grid_slaves(row=0, column=0)[0], self.check_entry):
            self._tips.append((Tip(w, t('tip_check_every'), wrap=self.skin.px(TIP_WRAP), left=True), 'tip_check_every'))
        for w in (sec.grid_slaves(row=1, column=0)[0], self.minutes_entry):
            self._tips.append((Tip(w, t('tip_stop_after'), wrap=self.skin.px(TIP_WRAP), left=True), 'tip_stop_after'))

        _, sec = self.section(left, 'sec_options')
        self.add_switch(sec, 'opt_tracker', 'tracker')
        self.advanced = Expander(sec, self.skin, on_toggle=lambda opened: self.fit_window())
        self._tr(self.advanced.label, 'adv_title')
        adv = self.advanced.body
        # Steam: Cỡ cửa sổ + Tự mở lại; Giả lập: Địa chỉ ADB (+ Tự mở lại khi giả lập chụp qua cửa sổ, cùng biến)
        self.steam_adv, self.emu_adv, self.emu_restore = self.emu.build_adv_frames(adv)
        row = ttk.Frame(self.steam_adv, style='CardInner.TFrame')
        row.pack(fill='x')
        self._tr(ttk.Label(row, style='Card.TLabel'), 'size_label').pack(side='left', padx=(0, px(BTN_GAP)))
        apply_btn = self._tr(ttk.Button(row, command=self.apply_window_size, style='Card.TButton'), 'btn_set_size')
        apply_btn.pack(side='right')
        self.apply_tip = Tip(apply_btn, t('tip_set_size'))
        self.size_box = ttk.Combobox(row, state='readonly', width=11, values=[size_text(s) for s in WINDOW_SIZES],
                                     style='Card.TCombobox')
        self.size_box.current(WINDOW_SIZES.index(tuple(self.cfg.window_size)))
        self.size_box.bind('<<ComboboxSelected>>', lambda e: self.on_size_selected())
        self.size_box.pack(side='right', padx=(0, px(BTN_GAP)))
        self._lockable += [(self.size_box, 'readonly'), (apply_btn, 'normal')]
        # pady 2 (ARB: 4): thẻ Game cao thêm hàng Steam | Giả lập, mục Nâng cao mở vẫn vừa cỡ chung TOOL_SIZE ở 100 %
        self.restore_var = self.add_check(self.steam_adv, 'auto_restore', 'auto_restore', pady=2)
        self.add_check(self.emu_restore, 'auto_restore', 'auto_restore', var=self.restore_var)
        self.add_check(adv, 'opt_tap_delay', 'tap_delay', pady=2)
        self.add_check(adv, 'opt_tap_offset', 'tap_offset', info=('title_tap_help', 'msg_tap_help'),
                       lo=f'{TAP_DELAY[0]:g}', hi=f'{TAP_DELAY[0] + TAP_JITTER:g}',
                       hold_lo=f'{TAP_HOLD[0]:g}', hold_hi=f'{TAP_HOLD[1]:g}')
        row = ttk.Frame(adv, style='CardInner.TFrame')
        if not self.hub:        # trong cửa sổ chung: đổi ngôn ngữ ở menu dưới Arky
            row.pack(fill='x', pady=(px(BTN_GAP), 0))
        self._tr(ttk.Label(row, style='Card.TLabel'), 'lang_label').pack(side='left', padx=(0, px(BTN_GAP)))
        self.lang_box = ttk.Combobox(row, state='readonly', width=11, values=list(i18n.LANGUAGES.values()),
                                     style='Card.TCombobox')
        self.lang_box.current(list(i18n.LANGUAGES).index(self.cfg.language))
        self.lang_box.bind('<<ComboboxSelected>>', lambda e: self.change_language())
        self.lang_box.pack(side='right')

        # Nút: chưa chạy = Bắt đầu; đang chạy = Tạm dừng + Dừng (F9); đang dừng = Dừng ngay (F9) (chữ trong render)
        row = ttk.Frame(left)
        row.pack(side='bottom', fill='x', pady=(px(2), 0))
        row.columnconfigure(0, weight=1, uniform='buttons')
        row.columnconfigure(1, weight=2, uniform='buttons')
        self.start_btn = self._tr(ttk.Button(row, command=self.start, style='Big.Accent.TButton'), 'btn_start')
        self.stop_btn = ttk.Button(row, command=self.stop, style='Big.Danger.TButton', state='disabled')
        self.pause_btn = ttk.Button(row, command=self.toggle_pause, state='disabled', style='Big.TButton')
        self.show_actions(False)

        # ---------------- Cột phải: theo dõi
        cards = ttk.Frame(right)
        cards.pack(fill='x')
        self.card_values = {}
        for i, key in enumerate(CARDS):
            card = ttk.Frame(cards, style='Card.TFrame', padding=self.skin.pad(TILE_PAD))
            card.grid(row=0, column=i, sticky='nsew', padx=(0 if i == 0 else px(CARD_GAP), 0))
            cards.columnconfigure(i, weight=1, uniform='card')
            self._tr(ttk.Label(card, style='CardTitle.TLabel'), 'card_' + key).pack(anchor='w')
            self.card_values[key] = ttk.Label(card, text=NO_DATA, style='CardValue.TLabel')
            self.card_values[key].pack(anchor='w')
        self.progress = ttk.Progressbar(right, mode='determinate', maximum=1.0, style='Run.Horizontal.TProgressbar')
        self.progress.pack(fill='x', pady=(px(CARD_GAP), 0))     # luôn hiện; không giới hạn phút: trống
        # tự xuống dòng theo độ rộng cột (trừ phần lùi vào): lý do dừng dài không kéo cửa sổ rộng ra
        self.progress_label = ttk.Label(right, text='', style='Muted.TLabel', wraplength=300, justify='left')
        right.bind('<Configure>', lambda e: self.progress_label.config(wraplength=max(200, e.width - px(INSET))))
        self.progress_label.pack(anchor='w', padx=(px(INSET), 0), pady=(px(TITLE_GAP), 0))

        self.tabs = ttk.Notebook(right)
        self.tabs.pack(fill='both', expand=True, pady=(px(CARD_GAP), 0))
        tab = ttk.Frame(self.tabs)
        self.tabs.add(tab)
        log_bottom = ttk.Frame(tab, padding=self.skin.pad((INSET, 4, 4, 4)))
        log_bottom.pack(side='bottom', fill='x')
        self._copied_job = None
        self.log_copied_label = ttk.Label(log_bottom, text='', style='Muted.TLabel')
        self.log_copied_label.pack(side='left')
        log_actions = ttk.Frame(log_bottom)
        log_actions.pack(side='right')
        self.copy_log_btn = self._tr(ttk.Button(log_actions, command=self.copy_log), 'btn_copy_log')
        self.copy_log_btn.pack(side='left')
        self.clear_log_btn = self._tr(ttk.Button(log_actions, command=self.clear_log), 'btn_clear_log')
        self.clear_log_btn.pack(side='left', padx=(px(BTN_GAP), 0))
        self.log_box = tk.Text(tab, height=8, width=48, state='disabled', font=self.skin.font(FONT_BODY),
                               relief='flat', borderwidth=0, highlightthickness=0, wrap='word', padx=px(INSET),
                               pady=px(4), spacing1=1)
        scroll = ttk.Scrollbar(tab, orient='vertical', command=self.log_box.yview)
        self.log_box.config(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.log_box.pack(side='left', fill='both', expand=True)
        tab = ttk.Frame(self.tabs)
        self.tabs.add(tab)
        bottom = ttk.Frame(tab, padding=self.skin.pad((INSET, 4, 4, 4)))
        bottom.pack(side='bottom', fill='x')
        self._tr(ttk.Button(bottom, command=self.open_logs), 'btn_open_logs').pack(side='right')
        self.history_reason = ttk.Label(bottom, text='', style='Muted.TLabel', wraplength=280, justify='left')
        self.history_reason.pack(side='left', fill='x', expand=True)
        self.history_totals = ttk.Label(tab, text='', style='Muted.TLabel', padding=self.skin.pad((INSET, 4, INSET, 4)))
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
        self.emu.show_source()
        self.emu.find_game(then=lambda: self.cfg.pin_game and self.emu.window_found and self.pin_game(True))
        self._showing_hint = True
        self.retranslate()
        try:
            Hotkey(self.cfg.stop_hotkey, lambda: self.root.after(0, self.stop))
        except Exception as e:
            self.write(t('err_hotkey', hotkey=self.cfg.stop_hotkey.upper(),
                         err=t('hotkey_taken') if isinstance(e, HotkeyTaken) else e), 'warn')
            self._hotkey_ok = False             # nút Dừng không ghi phím
            self.render()
        self._min_size = tuple(self.skin.px(n) for n in TOOL_SIZE)       # cỡ chung; nội dung cần hơn thì to hơn
        self.advanced.toggle()                  # cỡ nhỏ nhất đo lúc mục Nâng cao đang mở: mở / gập sau đó không đổi cỡ
        self.advanced.toggle()
        if not self.hub:
            root.deiconify()
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.after(100, self.pump)
        root.after(2000, self.watch_window)
        global _APP
        _APP = self

    # ------------------------------------------------------------ dựng giao diện
    def _tr(self, widget, key, **kw):
        """Đặt chữ theo ngôn ngữ hiện tại và ghi nhớ để đổi khi đổi ngôn ngữ."""
        self._texts.append((widget, key, kw))
        widget.config(text=t(key, **kw))
        return widget

    def section(self, parent, key):
        """Một mục ở cột trái: khung bo góc gồm tiêu đề (Section.TLabel chung) + nội dung. Trả về (hàng tiêu đề, khung
        nội dung)."""
        frame = ttk.Frame(parent, style='Card.TFrame', padding=self.skin.pad(CARD_PAD))
        frame.pack(fill='x', pady=(0, self.skin.px(CARD_GAP)))
        head = ttk.Frame(frame, style='CardInner.TFrame')
        head.pack(fill='x')
        self._tr(ttk.Label(head, style='Section.TLabel'), key).pack(side='left')
        content = ttk.Frame(frame, style='CardInner.TFrame')
        content.pack(fill='x', pady=(self.skin.px(TITLE_GAP), 0))
        return head, content

    def help_button(self, parent, title, message, **kw):
        """Nút ⓘ (ui_style.info_button) ngay sau một tuỳ chọn: bấm để xem giải thích (kw: tham số của nội dung)."""
        info_button(parent, self.skin, lambda: messagebox.showinfo(t(title), t(message, **kw), parent=self.root),
                    i18n.get_language).pack(side='left', padx=(self.skin.px(4), 0))

    def number_entry(self, parent, value, row, decimal=False, no_limit=False):
        var = tk.StringVar(value=str(value))
        # chỉ gõ / dán được chữ số (ô thập phân: thêm một dấu . hoặc ,)
        pattern = r'\d*([.,]\d*)?' if decimal else r'\d*'
        entry = ttk.Entry(parent, textvariable=var, width=7, justify='right', validate='key',
                          validatecommand=(parent.register(lambda text: re.fullmatch(pattern, text) is not None), '%P'))
        entry.grid(row=row, column=1, sticky='e', pady=1)
        var.trace_add('write', lambda *a: entry.config(style='TEntry'))     # sửa ô bị tô đỏ -> hết đỏ
        self._lockable.append((entry, 'normal'))
        if no_limit:                            # ô trống = không giới hạn: chữ mờ trong ô
            hint = Placeholder(entry, var)
            self._tr(hint.hint, 'ph_no_limit')
            self._hints.append(hint)
        return var, entry

    def number_row(self, parent, key, value, row, decimal=False, no_limit=False):
        if parent.grid_size() == (0, 0):
            parent.columnconfigure(0, weight=1)
        self._tr(ttk.Label(parent, style='Card.TLabel'), key).grid(row=row, column=0, sticky='w',
                                                                   padx=(0, self.skin.px(BTN_GAP)), pady=1)
        return self.number_entry(parent, value, row, decimal=decimal, no_limit=no_limit)

    def add_check(self, parent, key, attr, pady=0, info=None, tip=None, var=None, **kw):
        """Ô tích gắn với self.cfg.<attr> cho tuỳ chọn chỉ có tác dụng khi bấm Bắt đầu (UX.md §1): tích là lưu ngay,
        khoá khi đang chạy; `info`: (tiêu đề, nội dung) của nút ⓘ ngay sau (kw: tham số của nội dung); `tip`: khoá chú
        thích khi rê chuột; `var`: dùng chung biến của một ô khác (cùng cài đặt hiện ở hai chỗ). Trả về biến."""
        return self._option(parent, key, attr, 'TCheckbutton', True, pady, info, tip, var, kw)

    def add_switch(self, parent, key, attr):
        """Công tắc gạt (có tác dụng ngay, kể cả khi đang chạy) gắn với self.cfg.<attr>: bật / tắt là lưu ngay."""
        return self._option(parent, key, attr, 'Switch.TCheckbutton', False, 0, None, None, None, {})

    def _option(self, parent, key, attr, style, lock, pady, info, tip, var, kw):
        var = var if var is not None else tk.BooleanVar(value=bool(getattr(self.cfg, attr)))
        pady = self.skin.px(pady) if pady else 0
        if info:
            row = ttk.Frame(parent, style='CardInner.TFrame')
            row.pack(anchor='w', pady=(pady, 0))
            parent, pady = row, 0
        check = self._tr(ttk.Checkbutton(parent, variable=var, style=style), key)
        check.pack(side='left' if info else 'top', anchor='w', pady=(pady, 0))
        if info:
            self.help_button(parent, *info, **kw)
        if tip:
            self._tips.append((Tip(check, t(tip), wrap=self.skin.px(TIP_WRAP), left=True), tip))

        def changed(*_):
            setattr(self.cfg, attr, bool(var.get()))
            if style.startswith('Switch'):
                slide_switch(check, bool(var.get()))
            self.save_settings(quiet=True)
        var.trace_add('write', changed)
        if lock:
            self._lockable.append((check, 'normal'))
        return var

    def change_server(self):
        """Chọn máy chủ: lưu ngay (bot đọc cfg.server mỗi lần xét việc Request)."""
        self.server_box.selection_clear()
        self.cfg.server = list(SERVERS)[self.server_box.current()]
        self.save_settings(quiet=True)

    def sync_sell_at(self):
        """Ô "Bán khi kho có" chỉ nhập được khi bật Bán đồ và chưa chạy."""
        on = self.state not in BUSY and bool(self.task_vars['sell'].get())
        self.sell_at_entry.config(state='normal' if on else 'disabled')
        self.sell_at_label.config(state='normal' if on else 'disabled')

    def show_actions(self, busy):
        """Hàng nút dưới cột trái: chưa chạy = Bắt đầu; đang chạy = Tạm dừng + Dừng."""
        for btn in (self.start_btn, self.pause_btn, self.stop_btn):
            btn.grid_forget()
        if busy:
            self.pause_btn.grid(row=0, column=0, sticky='ew')
            self.stop_btn.grid(row=0, column=1, sticky='ew', padx=(self.skin.px(BTN_GAP), 0))
        else:
            self.start_btn.grid(row=0, column=0, columnspan=2, sticky='ew')

    def render_bar(self):
        """4 nút góc trên bên phải: biểu tượng theo trạng thái, chú thích nói việc nút sẽ làm khi bấm lúc đó."""
        bar, sound, pin = self.bar, self.cfg.sound, self.cfg.pin_game
        bar.show('sound', 'bell' if sound else 'bell_off', on=sound,
                 tip=t('tip_sound_turn_off' if sound else 'tip_sound_turn_on'))
        bar.show('pin', 'pin' if pin else 'pin_off', on=pin, tip=t('tip_unpin' if pin else 'tip_pin'))
        bar.show('size', 'shrink', enabled=self.state in BUSY, tip=t('tip_tracker'))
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
            play_sound(True)            # vừa bật: nghe thử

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
        """Cỡ nhỏ nhất của cửa sổ = cỡ lớn nhất nội dung từng cần: chỉ tăng, không co lại."""
        self.root.update_idletasks()
        need = self.root.winfo_reqwidth(), self.root.winfo_reqheight()
        self._min_size = tuple(max(a, b) for a, b in zip(self._min_size, need))
        self.root.minsize(*self._min_size)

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
        """Từ cửa sổ chung: người dùng vừa đổi ngôn ngữ ở tool khác."""
        if code in i18n.LANGUAGES and code != self.cfg.language:
            self.lang_box.current(list(i18n.LANGUAGES).index(code))
            self.change_language()

    def retranslate(self):
        """Dựng lại mọi chữ theo ngôn ngữ hiện tại. Chữ phụ thuộc trạng thái nằm trong các helper (render_bar,
        show_window_status, load_history, render) mà cả lúc dựng lẫn lúc trạng thái đổi cùng gọi."""
        for widget, key, kw in self._texts:
            widget.config(text=t(key, **kw))
        self.apply_tip.text = t('tip_set_size')
        for tip, key in self._tips:
            tip.text = t(key)
        self.tabs.tab(0, text=t('tab_log'))
        self.tabs.tab(1, text=t('tab_history'))
        for name, key, _ in HISTORY_COLUMNS:
            self.history.heading(name, text=t(key), anchor='w' if name in ('started', 'outcome') else 'e')
        self.render_bar()
        self.show_title()
        self.show_window_status()
        self.load_history()
        if self._showing_hint:
            self.log_box.configure(state='normal')
            self.log_box.delete('1.0', 'end')
            self.log_box.configure(state='disabled')
            self.write(t('hint'), 'info', stamp=False)
        self.render()

    def set_theme(self, theme):
        if theme != self.cfg.theme:
            self.toggle_theme()

    def toggle_theme(self):
        self.cfg.theme = 'dark' if self.cfg.theme == 'light' else 'light'
        self.apply_theme()
        self.save_settings(quiet=True)

    def palette(self):
        return PALETTES[self.cfg.theme]

    def apply_theme(self):
        c = self.palette()
        s = self.style
        s.theme_use('clam')
        self.skin.apply(c)
        apply_base_styles(s, c, FONT)       # phần chung của mọi tool (shared/ui_style.py), rồi style riêng của tool
        s.configure('Muted.TLabel', foreground=c['muted'])
        font = self.skin.font
        # liên kết "Xem hướng dẫn" của mục Game khi dùng giả lập (shared/emu_source.py)
        s.configure('Help.TLabel', background=c['card'], foreground=c['accent'], font=font(FONT_BODY + ('underline',)))
        s.configure('CardTitle.TLabel', background=c['card'], foreground=c['muted'], font=font(FONT_BODY))
        s.configure('CardValue.TLabel', background=c['card'], foreground=c['fg'], font=font(FONT_VALUE))
        # đệm nút trừ 1 mỗi bên cho viền focus 1 px của layout chung: nút giữ đúng cỡ cũ
        for kind, color in (('Accent', 'gold_fg'), ('Danger', 'accent_fg')):
            s.configure(f'{kind}.TButton', foreground=c[color], padding=(15, 1), font=font(FONT_STRONG))
            s.map(f'{kind}.TButton', foreground=[('disabled', c['disabled'])])
            s.configure(f'Big.{kind}.TButton', padding=(5, 4), font=font(FONT_STRONG))
        s.configure('Big.TButton', padding=(5, 4), font=font(FONT_BODY))
        s.map('TEntry', foreground=[('disabled', c['disabled'])])
        s.configure('TCombobox', background=c['bg'], foreground=c['fg'], padding=(6, 1))
        s.map('TCombobox', foreground=[('readonly', c['fg'])], selectbackground=[('readonly', c['panel'])],
              selectforeground=[('readonly', c['fg'])])
        # thanh tiến độ (ảnh vẽ sẵn, màu nhấn: Skin): `background` = màu 4 góc bo tròn = nền sau thanh
        s.configure('Run.Horizontal.TProgressbar', background=c['bg'], troughcolor=c['hover'], bordercolor=c['hover'],
                    thickness=6)
        s.configure('TNotebook', background=c['bg'], bordercolor=c['border'], tabmargins=(0, 0, 0, 0))
        s.configure('TNotebook.Tab', background=c['bg'], foreground=c['muted'], padding=(12, 3, 12, 5))
        s.map('TNotebook.Tab', foreground=[('selected', c['fg']), ('active', c['fg'])],
              padding=[('selected', s.lookup('TNotebook.Tab', 'padding'))])
        s.configure('Treeview', background=c['panel'], fieldbackground=c['panel'], foreground=c['fg'],
                    bordercolor=c['panel'], lightcolor=c['panel'], darkcolor=c['panel'], rowheight=20)
        s.map('Treeview', background=[('selected', c['accent'])], foreground=[('selected', c['accent_fg'])])
        s.configure('Treeview.Heading', background=c['bg'], foreground=c['muted'], bordercolor=c['border'],
                    lightcolor=c['bg'], darkcolor=c['bg'], relief='flat', font=font(FONT_BODY))
        s.map('Treeview.Heading', background=[('active', c['hover'])])
        s.configure('Empty.TLabel', background=c['panel'], foreground=c['muted'])
        s.configure('TScrollbar', background=c['panel'], troughcolor=c['panel'], bordercolor=c['panel'],
                    lightcolor=c['panel'], darkcolor=c['panel'])
        self.root.configure(bg=c['bg'])
        self.divider.config(bg=mix(c['bg'], c['border'], 0.5))
        self.log_box.config(bg=c['panel'], fg=c['fg'], insertbackground=c['fg'],
                            selectbackground=c['accent'], selectforeground=c['accent_fg'])
        for tag, key in LOG_COLORS.items():
            self.log_box.tag_configure(tag, foreground=c[key])
        for box in (self.server_box, self.size_box, self.lang_box, self.device_box):   # danh sách thả xuống (Listbox riêng của Tk)
            color_dropdown(box, c)
        self.render_bar()
        self.show_window_status()
        dark = self.cfg.theme == 'dark'
        dark_title_bar(self.root, dark)
        if self.tracker:
            self.tracker.configure(bg=c['bg'])
            dark_title_bar(self.tracker, dark)
        if self.hub:
            self.hub.report(theme=self.cfg.theme)

    # ------------------------------------------------------------ cửa sổ game / giả lập
    @property
    def window(self):
        """Cửa sổ game Steam (forge.GameWindow) hoặc giả lập (adb_game.AdbGame) theo nguồn đang chọn."""
        return self.emu.window

    @property
    def window_found(self):
        return self.emu.window_found

    def emulator_mode(self):
        return self.emu.emulator_mode()

    def show_title(self):
        self.root.title(APP_TITLE + ' - ' + t('src_emulator' if self.emulator_mode() else 'src_steam'))

    def find_window(self):
        """Tìm lại game (không khi đang chạy: bot đang giữ cửa sổ / máy đã tìm)."""
        return self.emu.find_window()

    def show_window_status(self):
        """Dòng trạng thái ở mục Game (gọi khi dựng, khi tìm lại, khi đổi ngôn ngữ / màu nền)."""
        self.emu.show_window_status()

    def _show_steam_status(self):
        """Dòng trạng thái cửa sổ game bản Steam (emu_source gọi khi đang chọn Steam)."""
        c = self.palette()
        if not self.window_found or not self.window.alive():
            text, color = t('win_missing'), c['bad']
        elif self.window.count > 1:
            text, color = t('win_many', n=self.window.count), c['bad']
        elif self.window.minimized():
            text, color = t('win_minimized'), c['warn']
        else:
            w, h = self.window.client_size()
            text, color = t('win_found', w=w, h=h), c['warn'] if needs_resize(w, h) else c['ok']
        self.win_label.config(text=text, foreground=color)

    def watch_window(self):
        if self.state not in BUSY and not self.emulator_mode():     # giả lập: dò bằng ADB tốn thời gian, chỉ khi bấm Tìm lại
            self.find_window()
        self.root.after(2000, self.watch_window)

    def on_size_selected(self):
        self.size_box.selection_clear()
        self.cfg.window_size = WINDOW_SIZES[self.size_box.current()]
        self.save_settings(quiet=True)

    def apply_window_size(self):
        if self.state in BUSY:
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
        """Trước khi chạy: cửa sổ game không đúng 16:9 hoặc quá hẹp thì tự đổi về cỡ đang chọn. Không đổi được mà ảnh
        vẫn đủ lớn thì chạy tiếp kèm cảnh báo."""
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
        if not self.window.alive() and not self.find_window():
            return
        if not self.pin_game(self.cfg.pin_game):
            self.write(t('pin_fail'), 'warn')

    def pin_game(self, on):
        """Ghim cửa sổ game; bỏ ghim = trả về đúng trạng thái trước khi tool ghim lần đầu."""
        hwnd = self.window.hwnd
        if on:
            remember_topmost(hwnd, self.window.is_topmost())
            self._pinned.add(hwnd)
            return self.window.set_topmost(True)
        if hwnd not in self._pinned:
            return True                         # tool chưa từng ghim cửa sổ này: không đụng tới
        self._pinned.discard(hwnd)
        before = topmost_before(hwnd)
        return before is None or self.window.set_topmost(before)

    # ------------------------------------------------------------ nhật ký / trạng thái
    def on_log(self, msg, level='info'):
        self.msgs.put(('log', msg, level))

    def on_update(self, bot):
        self.msgs.put(('update', None, None))

    def write(self, msg, level='info', stamp=True):
        """Một dòng nhật ký: giờ màu xám, nội dung tô màu theo loại. Dòng của bot đã có giờ ở đầu."""
        if stamp:
            self._showing_hint = False
        at_end = self.log_box.yview()[1] >= 0.999       # đang kéo lên đọc dòng cũ thì không giật về cuối
        self.log_box.configure(state='normal')
        if stamp:
            has_time = len(msg) > 8 and msg[2] == ':' and msg[5] == ':'
            stamp_text, msg = (msg[:8], msg[9:]) if has_time else (f'{datetime.now():%H:%M:%S}', msg)
            self.log_box.insert('end', stamp_text + '  ', 'time')
        self.log_box.insert('end', msg + '\n', level if level in LOG_COLORS else 'info')
        if at_end:
            self.log_box.see('end')
        self.log_box.configure(state='disabled')

    def pump(self):
        try:
            while True:
                kind, msg, level = self.msgs.get_nowait()
                if kind == 'log':
                    self.write(msg, level)
        except queue.Empty:
            pass
        if self.state in BUSY and self.bot and not self.bot.thread.is_alive():
            self.finish(self.bot.outcome or 'failed')
        self.render()
        self.root.after(100 if self.state in BUSY else 200, self.pump)

    def set_state(self, state):
        self.state = state
        busy = state in BUSY
        self.show_actions(busy)
        self.start_btn.config(state='disabled' if busy else 'normal')
        self.stop_btn.config(state='normal' if state == 'running' else 'disabled')
        self.pause_btn.config(state='normal' if state == 'running' else 'disabled')
        for widget, normal in self._lockable:
            widget.config(state='disabled' if busy else normal)
        self.sync_sell_at()
        self.emu.update_device_box()            # ô chọn giả lập: khoá khi chưa dò được máy nào
        for hint in self._hints:                # chữ mờ theo nền ô (khoá / mở)
            hint.refresh()
        self.render_bar()
        if self.tracker:
            self.tr_stop.config(state=self.stop_btn.cget('state'))
            self.tr_pause.config(state=self.pause_btn.cget('state'))
        self.render()

    def stop_text(self):
        """Chữ nút Dừng (cửa sổ chính + thanh theo dõi): đang dừng = Dừng ngay; kèm phím dừng nếu đăng ký được."""
        now = self.state == 'stopping'
        if self._hotkey_ok:
            return t('btn_stop_now' if now else 'btn_stop', hotkey=self.cfg.stop_hotkey.upper())
        return t('btn_stop_now_plain' if now else 'btn_stop_plain')

    def finish(self, outcome):
        self.set_state(outcome)
        self.hide_tracker()
        self.load_history()
        # người dùng tự bấm Dừng (nút, thanh theo dõi, phím dừng): đang ở máy -> không kêu, không nháy taskbar;
        # tự kết thúc: xong = âm xong, lỗi (kể cả lỗi sau khi đã bấm Dừng, bot ghi 'failed') = âm lỗi
        if outcome == 'stopped':
            return
        if self.cfg.sound:
            play_sound(outcome == 'done')
        flash_taskbar(ctypes.windll.user32.GetAncestor(self.root.winfo_id(), 2))     # GA_ROOT: cửa sổ ngoài cùng

    def shown_state(self):
        bot, shown = self.bot, self.state
        if shown == 'running' and bot and bot.waiting:
            shown = 'waiting'
        elif shown == 'running' and bot and bot.pause_requested:
            shown = 'paused' if bot.paused else 'pausing'
        return shown

    def render(self):
        """Mọi chữ / số phụ thuộc trạng thái chạy (nhãn trạng thái, nút Dừng / Tạm dừng, thẻ số, thanh tiến độ và
        dòng dưới nó, thanh theo dõi cùng chú thích nút). Gọi từ pump, set_state và retranslate."""
        bot = self.bot
        shown = self.shown_state()
        status = status_text(t('st_' + shown))
        self.status_label.config(text=status, style=f'{STATUS[shown]}.Pill.TLabel')
        if self.hub:
            self.hub.report(status=[STATUS[shown], t('st_' + shown)], busy=self.state in BUSY)
        # bot bắt đầu chờ game được mở lại (bị thu nhỏ): gọi người dùng một lần mỗi lượt chờ (nháy taskbar 3 lần + âm nhẹ)
        if shown == 'waiting' and not self._called:
            self._called = True
            win = self.tracker or self.root         # đang hiện thanh theo dõi: cửa sổ chính đã ẩn, nháy thanh theo dõi
            attention(ctypes.windll.user32.GetAncestor(win.winfo_id(), 2), sound=self.cfg.sound)
        elif shown != 'waiting':
            self._called = False
        pausing = bool(bot and bot.pause_requested and self.state == 'running')
        self.pause_btn.config(text=t('btn_resume' if pausing else 'btn_pause'))
        self.stop_btn.config(text=self.stop_text())
        if self.tracker:
            self.tr_pause.config(image=self.skin.bar_image('play' if pausing else 'pause'))
            self.tr_stop.config(text=self.stop_btn.cget('text'))
            self.tr_pause_tip.text = t('tip_resume' if pausing else 'tip_pause')
            self.tr_expand_tip.text = t('tip_expand')
        running = self.state in BUSY
        if bot and running:
            self.elapsed = bot.elapsed()           # không tính lúc tạm dừng
        for key in CARDS:
            self.card_values[key].config(text=str(getattr(bot, key)) if bot else NO_DATA)
        limit = (bot.cfg.max_minutes if bot else self.cfg.max_minutes) * 60
        self.progress['value'] = min(1.0, self.elapsed / limit) if bot and limit else 0
        if not bot:             # chưa chạy: tóm tắt các việc sẽ làm (luôn có, kể cả khi mọi việc đều tắt)
            self.progress_label.config(text=t('jobs_line', jobs=jobs_text(self.cfg)))
        elif shown == 'waiting':        # nhãn chỉ ghi "Đang chờ": lý do ở đây
            self.progress_label.config(text=t('prog_game_minimized'))
        elif running:
            where = screen_text(bot.screen_name) if bot.screen_name else NO_DATA
            self.progress_label.config(text=t('run_line_limit' if limit else 'run_line', time=duration(self.elapsed),
                                              left=duration(max(0.0, limit - self.elapsed)), screen=where))
        else:      # lý do dừng, bỏ phần " Image: <đường dẫn>" (đường dẫn đầy đủ vẫn có trong nhật ký)
            marker = t('image', path='').rstrip()
            self.progress_label.config(text=(bot.result or '').split(marker)[0])
        if self.tracker:
            self.tr_status.config(text=status, style=f'{STATUS[shown]}.Pill.TLabel')
            self.tr_counts.config(text=t('tracker_counts', sold=bot.sold if bot else 0,
                                         upgrades=bot.upgrades if bot else 0))
            self.tr_time.config(text=duration(self.elapsed))

    # ------------------------------------------------------------ thanh theo dõi thu nhỏ
    def show_tracker(self):
        """Ẩn cửa sổ chính, hiện thanh nhỏ luôn nằm trên cùng (số lần bán / nâng cấp, thời gian, nút Dừng)."""
        if self.tracker or self.state not in BUSY:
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
        self.tr_counts = ttk.Label(frame, text='')
        self.tr_counts.pack(side='left', padx=(0, px(CARD_GAP)))
        self.tr_time = ttk.Label(frame, text='', style='Muted.TLabel')
        self.tr_time.pack(side='left', padx=(0, px(CARD_GAP)))
        expand = ttk.Button(frame, image=self.skin.bar_image('expand'), style='Icon.TButton', command=self.hide_tracker)
        expand.pack(side='right', fill='y')
        self.tr_expand_tip = Tip(expand, '')        # chữ chú thích đặt trong render (đổi theo ngôn ngữ / trạng thái)
        self.tr_stop = ttk.Button(frame, text=self.stop_btn.cget('text'), command=self.stop,
                                  style='Danger.TButton', state=self.stop_btn.cget('state'))
        self.tr_stop.pack(side='right', fill='y', padx=(0, px(BTN_GAP)))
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
        rows = read_history(limit=None)     # đọc file một lần: 200 dòng mới nhất cho bảng, tất cả cho dải tổng
        for row in rows[:200]:
            outcome = row.get('outcome', '')
            iid = self.history.insert('', 'end', values=(
                row.get('started', '')[:16], row.get('minutes', ''), row.get('sold', ''), row.get('upgrades', ''),
                row.get('fevers', ''), t('out_' + outcome) if outcome in ('done', 'stopped', 'failed') else outcome))
            self.history_reasons[iid] = row.get('result', '')

        def total(key):
            return sum(int(r.get(key) or 0) for r in rows if (r.get(key) or '0').isdigit())
        self.history_totals.config(text=t('hist_totals', runs=len(rows), sold=total('sold'),
                                          upgrades=total('upgrades'), challenges=total('challenges'))
                                   if rows else '')
        if rows:                # có lần chạy: dải tổng trên bảng, bỏ chữ mờ
            self.history_totals.pack(side='top', fill='x', before=self.history_scroll)
            self.history_empty.place_forget()
        else:                   # trống: chữ mờ giữa bảng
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

    def copy_log(self):
        text = self.log_box.get('1.0', 'end-1c').strip()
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
        self.log_box.configure(state='normal')
        self.log_box.delete('1.0', 'end')
        self.log_box.configure(state='disabled')

    def open_logs(self):
        os.makedirs(LOGS, exist_ok=True)
        os.startfile(LOGS)

    # ------------------------------------------------------------ báo lỗi (shared/report.py)
    def open_report(self, kind):
        """Mở cửa sổ Báo lỗi (kind 'bug') / Góp ý ('idea') của tool, từ nút góc trên."""
        return report.open_report(self.root, kind, self.report_ctx, self.skin.colors, i18n.get_language())

    def report_details(self):
        """Dòng thông tin kỹ thuật riêng của tool trong cửa sổ Báo lỗi (nhãn tiếng Anh). Chỉ đọc cửa sổ game đã tìm thấy,
        không tìm lại, không bấm gì. Số serial của máy Android thật được che (<device>)."""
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
        adb = (self.adb_var.get() or '').strip()
        cfg = dict(asdict(self.cfg), window_size='x'.join(str(n) for n in self.cfg.window_size or ()),
                   source=self.source_var.get(), adb_address=device_text(adb) if adb else 'automatic')
        choices = {'source': ('steam', 'emulator'), 'adb_address': (cfg['adb_address'],),
                   'window_size': [f'{a}x{b}' for a, b in WINDOW_SIZES], 'theme': list(PALETTES),
                   'stop_hotkey': [f'f{n}' for n in range(1, 25)]}

        def settings(keys):
            return report.settings_text(cfg, keys, choices).replace('\n', ', ')
        last = next(iter(read_history(limit=1)), {})
        lines = [('Game window', game), ('Run state', self.state),
                 ('Tasks', settings(tuple(attr for _, attr, _ in TASKS) + ('sell_at',))),
                 ('Run settings', settings(('check_every', 'max_minutes', 'tap_delay', 'tap_offset', 'auto_restore',
                                            'source', 'adb_address'))),
                 ('Options', settings(('window_size', 'pin_game', 'tracker', 'sound', 'stop_hotkey', 'theme'))),
                 ('Last stop', ': '.join(v for v in (last.get('outcome'), last.get('result')) if v) or 'none')]
        return [(label, self.emu.hide_devices(str(val))) for label, val in lines]

    @staticmethod
    def report_files(pictures):
        """Các file cho file báo lỗi: log của 3 lần chạy gần nhất và logs/app_error.log. Gọi ở luồng riêng: không đụng
        tới Tk. Tích `pictures` thì thêm tối đa 20 ảnh lỗi gần nhất và 60 ảnh chẩn đoán gần nhất."""
        try:
            names = sorted(n for n in os.listdir(LOGS) if n.startswith('run_') and n.endswith('.log'))[-3:]
        except OSError:
            names = []
        if os.path.isfile(os.path.join(LOGS, 'app_error.log')):
            names.append('app_error.log')
        files = [(f'logs/{name}', os.path.join(LOGS, name), True) for name in names]
        if pictures:
            import glob
            picked = sorted(glob.glob(os.path.join(LOGS, '*.png')), key=os.path.getmtime)[-20:]
            folders = [d for d in sorted(glob.glob(os.path.join(LOGS, 'diag', 'run_*')), key=os.path.getmtime)
                       if glob.glob(os.path.join(d, '*.jpg'))]
            if folders:
                picked += sorted(glob.glob(os.path.join(folders[-1], '*.jpg')))[-60:]
            files += [('logs/' + os.path.relpath(f, LOGS).replace(os.sep, '/'), f, False) for f in picked]
        return files

    # ------------------------------------------------------------ thao tác
    @staticmethod
    def read_number(var, low, allow_empty=False):
        text = var.get().strip().replace(',', '.')
        if allow_empty and not text:
            return 0
        try:
            value = float(text)
        except ValueError:
            return None
        return value if math.isfinite(value) and value >= low else None    # 1e400 / nan / inf: ô sai

    def save_settings(self, quiet=False):
        """Đọc các ô nhập vào self.cfg rồi lưu. quiet=False: ô sai bị tô đỏ và trả về False (không lưu)."""
        checks = ((self.check_var, self.check_entry, MIN_CHECK_EVERY, False, 'check_every', float),
                  (self.minutes_var, self.minutes_entry, 0, True, 'max_minutes', float),
                  (self.sell_at_var, self.sell_at_entry, 0, True, 'sell_at', int))
        ok = True
        for var, entry, low, empty, attr, kind in checks:
            value = self.read_number(var, low, empty)
            if value is None or (kind is int and value != int(value)):
                if not quiet:
                    entry.config(style='Bad.TEntry')
                    ok = False
                continue
            setattr(self.cfg, attr, kind(value))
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

    def ready_window(self):
        """Tìm lại game ngay trước khi chạy. Tool khác trong cửa sổ chung đang chạy, không thấy game, giả lập chưa mở game
        hoặc không phải 16:9, hoặc đang mở hơn một cửa sổ Epic Seven bản Steam (không biết điều khiển cái nào) thì báo và
        trả về False."""
        if self.hub and self.hub.blocked:
            messagebox.showerror(t('title_error'), t('err_other_tool', name=self.hub.blocked), parent=self.root)
            return False
        if not self.find_window():
            messagebox.showerror(t('title_error'), t(self.emu.not_found_error_key()), parent=self.root)
            return False
        if self.emulator_mode():
            return self.emu.ready_emulator()
        if self.window.count > 1:
            messagebox.showerror(t('title_error'), t('err_many_windows', n=self.window.count), parent=self.root)
            return False
        return self.ensure_game_size()

    def start(self):
        if self.state in BUSY or not self.save_settings():
            return
        if not self.ready_window():
            return
        if self.cfg.pin_game:
            self.pin_game(True)                 # game mở lại sau khi tool ghim thì cửa sổ mới chưa được ghim
        self.emu.remember_devices()
        self._showing_hint = False
        self.log_box.configure(state='normal')
        self.log_box.delete('1.0', 'end')
        self.log_box.configure(state='disabled')
        self.tabs.select(0)
        w, h = (self.window.size if self.emulator_mode()
                else self.window.client_size() if self.window.alive() else (0, 0))
        where = (f'{self.window.emulator} ({device_text(self.window.serial)}, {w} × {h})' if self.emulator_mode()
                 else f'Steam ({w} × {h})')
        self.write(t('log_source', where=where))
        self.bot = ForgeBot(self.window, self.cfg, on_log=self.on_log, on_update=self.on_update)
        self.elapsed = 0.0
        self.set_state('running')
        self.bot.start()
        if self.cfg.tracker:
            self.show_tracker()

    def toggle_pause(self):
        """Tạm dừng sau bước đang làm / chạy tiếp."""
        if self.state != 'running' or not self.bot:
            return
        if self.bot.pause_requested:
            self.bot.resume()
        else:
            self.bot.request_pause()
        self.render()

    def stop(self):
        """Lần 1: bot làm nốt bước đang dở rồi dừng. Lần 2 (đang dừng): dừng ngay."""
        if not self.bot or self.state not in BUSY:
            return
        if self.state == 'stopping':
            self.bot.stop(now=True)
            return
        self.bot.stop()
        self.set_state('stopping')
        self.stop_btn.config(state='normal')        # bấm lần nữa (hoặc phím dừng) = dừng ngay
        if self.tracker:
            self.tr_stop.config(state='normal')

    def close(self):
        """Trả về False nếu người dùng chọn không đóng."""
        if self.state in BUSY:
            if not (self.hub and self.hub.gone) and not messagebox.askyesno(t('title_running'), t('ask_close'),
                                                                           parent=self.root):
                return False
            if self.bot:
                self.bot.stop(now=True)
        self.hide_tracker()
        self.save_settings(quiet=True)
        if self.window.alive():
            self.pin_game(False)                # đóng tool: trả cửa sổ game về trạng thái trước khi ghim
        self.emu.close()                        # đóng MaaTouch và phiên adb shell của giả lập
        self.root.destroy()


_APP = None             # cửa sổ tool đang mở (App): report_error mời báo lỗi trên nó
_LAST_ERROR = ''        # lỗi gần nhất trong giao diện: dòng "Last error" của báo lỗi


def report_error(exc, val, tb):
    """Lỗi trong giao diện: pythonw không có console, nên ghi vào logs/app_error.log. Lỗi đầu tiên: hỏi có muốn báo lỗi
    không (không bao giờ hỏi khi đang chạy); các lỗi sau, hoặc đang chạy: hộp thoại báo lỗi."""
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


def single_instance(name='Local\\E7IdleForge'):
    """Chỉ cho chạy một tool Idle Forge. Đã có thì đưa cửa sổ của nó lên trước và trả về False (shared/hub_link.py).
    Tiêu đề cửa sổ có thêm nguồn đang chọn (show_title: "... - Steam" / "... - Emulator" / "... - Giả lập")."""
    titles = [APP_TITLE] + [f'{APP_TITLE} - {i18n.STRINGS[key][lang]}' for key in ('src_steam', 'src_emulator')
                            for lang in i18n.LANGUAGES]
    return hub_link.single_instance(name, titles, tk_only=False, on_fail=True) is not None


def main():
    if not single_instance():
        return
    root = EmbeddedRoot(*sys.argv[2:4]) if sys.argv[1:2] == ['--embed'] else tk.Tk()     # --embed <khung> <màu nền>
    root.report_callback_exception = report_error
    App(root)
    root.mainloop()


if __name__ == '__main__':
    main()
