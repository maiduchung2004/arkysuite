"""Bộ chọn nguồn game (Steam / Giả lập) dùng chung cho các tool điều khiển game (Secret Shop, Auto Repeat Battle...).

Gồm:
- Thanh chia đoạn Steam | Giả lập, dòng trạng thái, nút Tìm lại, ô chọn máy, nút "Bật ADB giúp tôi" + "Cách bật ADB".
- Hai khung cài đặt Nâng cao riêng cho từng nguồn (steam_adv / emu_adv, gồm ô Địa chỉ ADB và khung emu_restore cho MEmu).
- Tìm giả lập ở luồng nền (không làm đứng giao diện), nhớ số serial máy Android thật để che trong báo cáo lỗi.
"""
from __future__ import annotations

import re
import threading
import time
import webbrowser
import tkinter as tk
from tkinter import messagebox, ttk

import report
from adb_game import BLUESTACKS_CONF, WINDOW_CAPTURE, AdbGame, detect_emulators, enable_bluestacks_adb
from ui_style import Placeholder

# "Cách bật ADB": mục Giả lập trong README đúng ngôn ngữ đang dùng
EMU_HELP = {
    'en': 'https://github.com/maiduchung2004/arkysuite/blob/main/secret-shop/README.md#emulators',
    'vi': 'https://github.com/maiduchung2004/arkysuite/blob/main/secret-shop/docs/README.vi.md'
          '#gi%E1%BA%A3-l%E1%BA%ADp',
}
ADB_DEVICE = re.compile(r"(device ')([^'\s]+)(')")      # máy trong lỗi của adb: device 'R5CT...' not found

# Chuỗi EN/VI chung cho phần chọn Steam / Giả lập (các tool merge vào STRINGS của mình và có thể ghi đè 3 câu riêng)
TEXTS = {
    'src_steam': {'vi': 'Steam', 'en': 'Steam'},
    'src_emulator': {'vi': 'Giả lập', 'en': 'Emulator'},
    'emu_choose': {'vi': 'Chọn giả lập', 'en': 'Choose emulator'},
    'emu_auto': {'vi': 'Tự động', 'en': 'Automatic'},
    'emu_choice_offline': {'vi': '{name} (chưa kết nối)', 'en': '{name} (not connected)'},
    'emu_preferred_missing': {'vi': 'Máy đã chọn chưa kết nối', 'en': 'Selected emulator is not connected'},
    'emu_found': {'vi': '{name} ({w} × {h})', 'en': '{name} ({w} × {h})'},
    'emu_found_nosize': {'vi': '{name} (chưa có màn hình)', 'en': '{name} (screen not ready)'},
    'emu_none': {'vi': 'Không thấy giả lập đang chạy', 'en': 'No emulator is running'},
    'emu_searching': {'vi': 'Đang tìm giả lập…', 'en': 'Looking for an emulator…'},
    'emu_adb_off': {'vi': 'BlueStacks đang tắt ADB', 'en': 'ADB is off in BlueStacks'},
    'emu_no_device': {'vi': 'Chưa kết nối được qua ADB', 'en': 'Cannot connect over ADB'},
    'emu_adb_refused': {'vi': 'Giả lập đang chặn lệnh ADB', 'en': 'The emulator blocks ADB'},
    'emu_help': {'vi': 'Cách bật ADB', 'en': 'How to turn on ADB'},
    'btn_enable_adb': {'vi': 'Bật ADB giúp tôi', 'en': 'Turn on ADB for me'},
    'title_enable_adb': {'vi': 'Bật ADB cho BlueStacks', 'en': 'Turn on ADB in BlueStacks'},
    'msg_enable_adb': {
        'vi': 'BlueStacks chỉ nhận thay đổi này khi mở lại.\n\nBấm OK rồi đóng BlueStacks (nút X ở góc trên bên phải). '
              'BlueStacks đóng hẳn thì tool bật ADB. Sau đó mở lại BlueStacks, vào Epic Seven rồi bấm Tìm lại.',
        'en': 'BlueStacks only picks up this change when it starts.\n\nPress OK, then close BlueStacks (the X at the top '
              'right). Once BlueStacks has closed, the tool turns ADB on. Then open BlueStacks again, open Epic Seven '
              'and press Find again.'},
    'emu_wait_close': {'vi': 'Đang chờ BlueStacks đóng…', 'en': 'Waiting: close BlueStacks'},
    'emu_adb_on': {'vi': 'ADB đã bật: mở BlueStacks', 'en': 'ADB is on: open BlueStacks'},
    'log_adb_enabled': {
        'vi': 'Đã bật ADB cho BlueStacks. Mở lại BlueStacks, vào Epic Seven rồi bấm Tìm lại. (Cài đặt cũ của '
              'BlueStacks được giữ ở {path})',
        'en': 'ADB is now on in BlueStacks. Open BlueStacks again, open Epic Seven and press Find again. (The old '
              'BlueStacks settings are kept in {path})'},
    'log_adb_wait_over': {
        'vi': 'Chờ quá 10 phút mà BlueStacks chưa đóng: chưa bật ADB. Bấm "Bật ADB giúp tôi" lần nữa khi sẵn sàng.',
        'en': 'BlueStacks did not close within 10 minutes, so ADB was not turned on. Press "Turn on ADB for me" again '
              'when ready.'},
    'err_enable_adb': {
        'vi': 'Không sửa được cài đặt của BlueStacks ({e}).\n\nHãy bật tay: trong BlueStacks mở Cài đặt → Nâng cao → '
              'bật Android Debug Bridge (ADB).',
        'en': 'Could not change the BlueStacks settings ({e}).\n\nTurn it on yourself: in BlueStacks open Settings → '
              'Advanced → turn on Android Debug Bridge (ADB).'},
    'err_emu_adb_off': {
        'vi': 'BlueStacks đang tắt ADB nên tool không bấm được vào game. Bấm "Bật ADB giúp tôi" ở mục Game.',
        'en': 'ADB is off in BlueStacks, so the tool cannot tap in the game. Press "Turn on ADB for me" under Game.'},
    'adb_address': {'vi': 'Địa chỉ ADB:', 'en': 'ADB address:'},
    'ph_auto': {'vi': 'tự dò', 'en': 'auto'},
    'err_emu_none': {
        'vi': 'Không kết nối được giả lập. Bật ADB trong giả lập (bấm "Cách bật ADB") rồi bấm Tìm lại.',
        'en': 'Cannot connect to the emulator. Turn on ADB in the emulator (see "How to turn on ADB"), then press '
              'Find again.'},
    'err_emu_preferred_missing': {
        'vi': 'Mở lại giả lập đã chọn rồi bấm Tìm lại, hoặc chọn máy khác trong mục Game.',
        'en': 'Reopen the selected emulator and press Find again, or choose another emulator under Game.'},
    'err_emu_no_game': {
        'vi': 'Epic Seven chưa mở trong giả lập ({name}). Mở game rồi bấm lại.',
        'en': 'Epic Seven is not open in the emulator ({name}). Open the game, then try again.'},
    'err_emu_ratio': {
        'vi': 'Màn hình giả lập đang là {w} × {h}. Trong cài đặt giả lập, chọn độ phân giải 16:9 nằm ngang '
              '(1280 × 720 hoặc 1920 × 1080) rồi bấm lại.',
        'en': 'The emulator screen is {w} × {h}. In the emulator settings, choose a 16:9 landscape resolution '
              '(1280 × 720 or 1920 × 1080), then try again.'},
    'log_source': {'vi': 'Chạy trên: {where}', 'en': 'Running on: {where}'},
    'log_emu_methods': {
        'vi': 'Giả lập: chụp màn hình bằng {capture} ({ms} ms một ảnh), bấm bằng {touch}.',
        'en': 'Emulator: screen capture with {capture} ({ms} ms per frame), taps with {touch}.'},
    'log_emu_fallback': {
        'vi': 'Giả lập: {old} lỗi, chuyển sang {new}.',
        'en': 'Emulator: {old} failed, switched to {new}.'},
}


def device_text(serial):
    """Số serial ADB trong chữ của báo lỗi / tự kiểm tra: của giả lập (emulator-5554, 127.0.0.1:5555) thì giữ, của máy
    Android thật (số máy, địa chỉ mạng) thì <device>."""
    return serial if serial and report.EMULATOR_SERIAL.fullmatch(serial) else '<device>'


class EmulatorSource:
    """Điều phối chọn nguồn Steam / Giả lập, dò máy nền, chọn máy, bật ADB BlueStacks và che serial."""

    def __init__(self, *, root, skin, steam_window, base, t, tr, get_lang, palette,
                 is_bot, is_scanning=lambda: False, is_pinned=lambda: False, pinned_hwnds=None,
                 pin_game=lambda on: None, fit_window=lambda: None, log=lambda msg, level='info': None,
                 save_settings=lambda: None, on_title=lambda: None, on_steam_status=lambda: None,
                 lock_on_search=lambda: (), settings_widgets=None, hints=None,
                 saved_source=None, adb_serial='', emulator_choice=(), help_urls=EMU_HELP,
                 adb_cls=None, detect_fn=None, enable_adb_fn=None, ask_fn=None, err_fn=None):
        self.root = root
        self.skin = skin
        self.steam_window = steam_window
        self.base = base
        self.t = t
        self._tr = tr
        self.get_lang = get_lang
        self.palette = palette
        self._is_bot = is_bot
        self._is_scanning = is_scanning
        self._is_pinned = is_pinned
        self._pinned = pinned_hwnds if pinned_hwnds is not None else set()
        self._pin_game = pin_game
        self._fit_window = fit_window
        self._log = log
        self._save_settings = save_settings
        self._on_title = on_title
        self._on_steam_status = on_steam_status
        self._lock_on_search = lock_on_search
        self._settings_widgets = settings_widgets if settings_widgets is not None else []
        self._hints = hints if hints is not None else []
        self._help_urls = help_urls
        self._adb_cls = adb_cls or (lambda: AdbGame)
        self._detect_fn = detect_fn or detect_emulators
        self._enable_adb_fn = enable_adb_fn or enable_bluestacks_adb
        self._ask_fn = ask_fn or (lambda title, msg: messagebox.askokcancel(title, msg))
        self._err_fn = err_fn or (lambda title, msg: messagebox.showerror(title, msg))

        self.adb_wait = None            # nút "Bật ADB giúp tôi": lúc bắt đầu chờ BlueStacks đóng
        self.adb_turned_on = False      # đã bật ADB, chờ người dùng mở lại BlueStacks
        self._seen_serials = frozenset()
        self.emu_window = self._adb_cls()(base=base, serial=(adb_serial or None))
        self.window = self.steam_window
        self.window_found = False
        self.window_size = (0, 0)
        self.emulator_choice = tuple(emulator_choice or ())
        self.search_id = 0              # find_game: lần tìm giả lập mới nhất (kết quả cũ hơn thì bỏ)
        self.searching = False          # find_game: đang tìm giả lập ở luồng nền
        self.source_var = tk.StringVar(value=self.initial_source(saved_source))
        self.source_btns = []
        self.adb_var = tk.StringVar(value=adb_serial or '')

        # Các widget tạo trong build_game_card / build_adv_frames
        self.win_row = self.win_label = self.find_btn = None
        self.emu_rows = self.device_box = self.fix_row = self.enable_btn = self.help_link = None
        self.steam_adv = self.emu_adv = self.emu_restore = None

    # ------------------------------------------------------------ dựng giao diện
    def build_game_card(self, sec):
        """Dựng nội dung thẻ Game: nút chia đoạn Steam | Giả lập, dòng trạng thái + nút Tìm lại, chọn máy + trợ giúp ADB."""
        track = ttk.Frame(sec, style='SegTrack.TFrame', padding=self.skin.px(2))
        track.pack(anchor='w', pady=(0, 6))
        self.source_btns = []
        for value, key in (('steam', 'src_steam'), ('emulator', 'src_emulator')):
            seg = self._tr(ttk.Radiobutton(track, variable=self.source_var, value=value, style='Seg.TRadiobutton',
                                           width=9, command=self.change_source), key)
            seg.pack(side='left')
            self._settings_widgets.append((seg, 'normal'))
            self.source_btns.append(seg)
        row = self.win_row = ttk.Frame(sec, style='CardInner.TFrame')
        row.pack(fill='x')
        self.find_btn = self._tr(ttk.Button(row, command=self.find_game, style='Card.TButton'), 'btn_find')
        self.find_btn.pack(side='right', padx=(12, 0))
        # width=1: dòng trạng thái tự xuống dòng theo bề rộng được cấp, không tự đòi bề rộng; nếu không bề rộng cột và
        # chỗ xuống dòng đẩy qua lại mãi (Idle Forge: đứng giao diện ở 150 %, Giả lập, đổi en -> vi)
        self.win_label = ttk.Label(row, text='', style='Card.TLabel', width=1)
        self.win_label.pack(side='left', fill='x', expand=True)
        self.win_label.bind('<Configure>', lambda e: self.win_label.config(wraplength=e.width))
        self._settings_widgets.append((self.find_btn, 'normal'))
        self.emu_rows = ttk.Frame(sec, style='CardInner.TFrame')
        self._tr(ttk.Label(self.emu_rows, style='Card.TLabel'), 'emu_choose').pack(anchor='w', pady=(6, 2))
        self.device_box = ttk.Combobox(self.emu_rows, state='readonly', style='Card.TCombobox', width=16)
        self.device_box.pack(fill='x')
        self.device_box.bind('<<ComboboxSelected>>', self.select_device)
        self._settings_widgets.append((self.device_box, 'readonly'))
        self.fix_row = ttk.Frame(self.emu_rows, style='CardInner.TFrame')
        self.enable_btn = self._tr(ttk.Button(self.fix_row, command=self.enable_adb, style='Card.TButton'),
                                   'btn_enable_adb')
        self.help_link = self._tr(ttk.Label(self.fix_row, style='Help.TLabel', cursor='hand2'), 'emu_help')
        self.help_link.bind('<Button-1>', lambda e: webbrowser.open(
            self._help_urls.get(self.get_lang(), self._help_urls['en'])))

    def build_adv_frames(self, adv):
        """Tạo hai khung Nâng cao (steam_adv / emu_adv), gồm ô Địa chỉ ADB và khung emu_restore cho giả lập chụp qua cửa sổ."""
        src_adv = ttk.Frame(adv, style='CardInner.TFrame')
        src_adv.pack(fill='x')
        self.steam_adv = ttk.Frame(src_adv, style='CardInner.TFrame')
        self.emu_adv = ttk.Frame(src_adv, style='CardInner.TFrame')
        row = ttk.Frame(self.emu_adv, style='CardInner.TFrame')
        row.pack(fill='x', pady=(0, 4))
        self._tr(ttk.Label(row, style='Card.TLabel'), 'adb_address').pack(side='left', padx=(0, 6))
        adb_entry = ttk.Entry(row, textvariable=self.adb_var, width=18)
        adb_entry.pack(side='right')
        adb_entry.bind('<Return>', lambda e: self.apply_adb_address())
        adb_entry.bind('<FocusOut>', lambda e: self.apply_adb_address(), add='+')
        self._settings_widgets.append((adb_entry, 'normal'))
        hint = Placeholder(adb_entry, self.adb_var)
        self._tr(hint.hint, 'ph_auto')
        self._hints.append(hint)
        self.emu_restore = ttk.Frame(self.emu_adv, style='CardInner.TFrame')
        return self.steam_adv, self.emu_adv, self.emu_restore

    # ------------------------------------------------------------ nguồn game
    def emulator_mode(self):
        return self.source_var.get() == 'emulator'

    def initial_source(self, saved=None):
        """Lựa chọn đã lưu; lần đầu: thấy cửa sổ Steam thì Steam, không thấy mà có giả lập đang chạy thì Giả lập."""
        if saved in ('steam', 'emulator'):
            return saved
        if self.steam_window.find():
            return 'steam'
        try:
            return 'emulator' if self._detect_fn() else 'steam'
        except Exception:
            return 'steam'

    def show_source(self):
        """Bot điều khiển nguồn đang chọn; mục Nâng cao chỉ hiện những tuỳ chọn dùng được với nguồn đó."""
        emu = self.emulator_mode()
        self.window = self.emu_window if emu else self.steam_window
        if not emu:
            self.emu_window.close()             # rời giả lập: đóng phiên adb shell mở sẵn
        self.window_found = False
        if self.steam_adv is not None and self.emu_adv is not None:
            (self.steam_adv if emu else self.emu_adv).pack_forget()
            (self.emu_adv if emu else self.steam_adv).pack(fill='x')
        self._on_title()

    def change_source(self):
        if self._is_bot() or self._is_scanning():
            self.source_var.set('emulator' if self.window is self.emu_window else 'steam')
            return
        if self._is_pinned() and self.window_found:
            self._pin_game(False)               # bỏ ghim cửa sổ cũ (trả về như trước)
        self.show_source()
        self.find_game(then=self.after_source)
        self._fit_window()

    def after_source(self):
        if self._is_pinned() and self.window_found:
            self._pin_game(True)
        self._fit_window()

    # ------------------------------------------------------------ tìm cửa sổ / giả lập
    @staticmethod
    def find_emulator(game, choice):
        if not game.find():
            return False
        if choice and (game.emulator, game.serial) != choice:
            if choice not in game.devices or not game.select(choice[1]):
                game.problem = 'adb_preferred_missing'
                return False
        game.read_size()
        return True

    def find_window(self):
        if self._is_bot():
            return self.window_found
        emu = self.emulator_mode()
        self.window_found = self.find_emulator(self.window, self.emulator_choice) if emu else self.window.find()
        if self.window_found and emu:
            self.window_size = self.window.size
        elif self.window_found:
            import win32gui
            _, _, w, h = win32gui.GetClientRect(self.window.hwnd)
            self.window_size = (w, h)
        self.show_window_status()
        return self.window_found

    def find_game(self, then=None):
        """Tìm game: Steam tìm ngay; Giả lập tìm ở luồng nền để không làm đứng giao diện."""
        if self._is_scanning():
            return
        self.search_id += 1
        if not self.emulator_mode() or self._is_bot():
            if self.searching and not self._is_bot():
                for btn in self._lock_on_search():
                    btn.config(state='normal')
            self.searching = False
            self.find_window()
            then and then()
            return
        sid, old, box = self.search_id, self.emu_window, []
        game = self._adb_cls()(base=old.base, serial=old.wanted, adb=old.adb)
        choice = self.emulator_choice

        def work():
            try:
                found = self.find_emulator(game, choice)
            except Exception:
                found = False
            box.append(found)

        def done():
            if not box:
                self.root.after(30, done)
                return
            if sid != self.search_id or not self.emulator_mode() or self._is_bot():
                game.close()
                return
            repin = self._is_pinned() and old.hwnd in self._pinned and old.hwnd != game.hwnd
            if repin:
                self._pin_game(False)
            self.emu_window, self.window = game, game
            self.remember_devices()
            if repin and box[0]:
                self._pin_game(True)
            old.close()
            self.window_found, self.window_size = box[0], game.size
            self.searching = False
            for btn in self._lock_on_search():
                btn.config(state='normal')
            self.show_window_status()
            then and then()

        threading.Thread(target=work, daemon=True).start()
        self.window_found, self.searching = False, True
        self.show_emulator_status()
        for btn in self._lock_on_search():
            btn.config(state='disabled')
        self.root.after(30, done)

    # ------------------------------------------------------------ chọn máy & địa chỉ ADB
    def select_device(self, _event=None):
        """Chọn máy điều khiển hoặc để tool tự dò."""
        self.device_box.selection_clear()
        w = self.emu_window
        if self._is_bot() or self._is_scanning() or self.searching:
            self.update_device_box()
            return
        i = self.device_box.current()
        if i == 0:
            self.emulator_choice = ()
            self._save_settings()
            self.find_game()
            return
        if not 1 <= i <= len(w.devices):
            return
        if self._is_pinned() and self.window_found:
            self._pin_game(False)
        choice = w.devices[i - 1]
        if w.select(choice[1]):
            self.emulator_choice = choice
            self.window_found = True
            w.problem = None
            self.remember_devices()
            w.read_size()
            self.window_size = w.size
            self.show_window_status()
            self._save_settings()
        if self._is_pinned() and self.window_found:
            self._pin_game(True)

    def update_device_box(self):
        if self.device_box is None:
            return
        devices = self.emu_window.devices
        values = [self.t('emu_auto'), *(f'{name} · {serial}' for name, serial in devices)]
        disabled = self.searching or self._is_bot() or self._is_scanning() or (not devices and not self.emulator_choice)
        self.device_box.config(values=values, state='disabled' if disabled else 'readonly')
        if not self.emulator_choice:
            self.device_box.current(0)
        elif self.emulator_choice in devices:
            self.device_box.current(devices.index(self.emulator_choice) + 1)
        else:
            self.device_box.set(self.t('emu_choice_offline', name=self.emulator_choice[0]))

    def apply_adb_address(self):
        """Địa chỉ ADB tự nhập (vd. 127.0.0.1:5555 cho BlueStacks Hyper-V); để trống = tự dò."""
        value = self.adb_var.get().strip() or None
        if value != self.emu_window.wanted:
            self.remember_devices()
            self.emu_window.wanted = value
            self.emulator_choice = ()
            if self.emulator_mode() and not self._is_bot():
                self.find_game()

    # ------------------------------------------------------------ trạng thái & bật ADB BlueStacks
    def show_window_status(self):
        if self.emulator_mode():
            self.show_emulator_status()
            return
        self.show_rows(None)
        self._on_steam_status()

    def show_emulator_status(self):
        self.update_device_box()
        if self.searching:
            self.win_label.config(text='● ' + self.t('emu_searching'), foreground=self.palette()['muted'])
            self.show_rows(None)
            return
        w, c = self.emu_window, self.palette()
        if self.window_found:
            text = (self.t('emu_found', name=w.emulator, w=w.size[0], h=w.size[1]) if w.size[0]
                    else self.t('emu_found_nosize', name=w.emulator))
        else:
            text = self.t({'adb_no_emulator': 'emu_none', 'adb_off_bluestacks': 'emu_adb_off',
                           'adb_refused': 'emu_adb_refused',
                           'adb_preferred_missing': 'emu_preferred_missing'}.get(w.problem, 'emu_no_device'))
        if self.window_found or w.problem == 'adb_off_bluestacks':
            self.adb_turned_on = False
        if not self.window_found and (self.adb_wait or self.adb_turned_on):
            wait = bool(self.adb_wait)
            self.win_label.config(text='● ' + self.t('emu_wait_close' if wait else 'emu_adb_on'),
                                  foreground=c['warn' if wait else 'ok'])
            self.show_rows(None)
            return
        self.win_label.config(text='● ' + text, foreground=c['ok'] if self.window_found else c['bad'])
        if self.emu_restore is not None:
            by_window = self.window_found and w.emulator in WINDOW_CAPTURE
            if by_window != bool(self.emu_restore.winfo_manager()):
                if by_window:
                    self.emu_restore.pack(fill='x')
                else:
                    self.emu_restore.pack_forget()
                self._fit_window()
        if self.window_found or w.problem == 'adb_preferred_missing':
            self.show_rows(None)
        else:
            self.enable_btn.pack_forget()
            self.help_link.pack_forget()
            if w.problem == 'adb_off_bluestacks':
                self.enable_btn.pack(side='left', padx=(0, 10))
            self.help_link.pack(side='left')
            self.show_rows(self.fix_row)

    def show_rows(self, widget):
        """Hiện ô chọn máy trong chế độ Giả lập và thêm trợ giúp ADB khi cần."""
        if not self.emulator_mode():
            self.fix_row.pack_forget()
            self.emu_rows.pack_forget()
            return
        if widget is None:
            self.fix_row.pack_forget()
        else:
            widget.pack(anchor='w', pady=(6, 0))
        self.emu_rows.pack(fill='x', after=self.win_row)

    def enable_adb(self):
        """Nút "Bật ADB giúp tôi" (BlueStacks tắt ADB): đợi BlueStacks đóng hẳn rồi mới bật ADB trong bluestacks.conf."""
        if self.adb_wait or not self._ask_fn(self.t('title_enable_adb'), self.t('msg_enable_adb')):
            return
        self.adb_wait = time.time()
        self.wait_bluestacks()

    def wait_bluestacks(self):
        if not self.adb_wait:
            return
        if not self.emulator_mode():
            self.adb_wait = None
            return
        if self._detect_fn is detect_emulators:
            if getattr(self, '_probing_bs', False):
                return
            self._probing_bs = True

            def probe():
                try:
                    running = any(e['name'] == 'BlueStacks' for e in detect_emulators())
                except Exception:
                    running = True
                try:
                    self.root.after(0, lambda: self._on_bluestacks_probe(running))
                except Exception:
                    self._probing_bs = False
            threading.Thread(target=probe, daemon=True).start()
            return
        try:
            running = any(e['name'] == 'BlueStacks' for e in self._detect_fn())
        except Exception:
            running = True
        self._on_bluestacks_probe(running)

    def _on_bluestacks_probe(self, running):
        self._probing_bs = False
        if not self.adb_wait:
            return
        if not self.emulator_mode():
            self.adb_wait = None
            return
        if running:
            if time.time() - self.adb_wait > 600:
                self.adb_wait = None
                self._log(self.t('log_adb_wait_over'), 'warn')
            else:
                self.root.after(1000, self.wait_bluestacks)
            self.show_window_status()
            return
        self.adb_wait = None
        try:
            self._enable_adb_fn()
        except OSError as e:
            self.show_window_status()
            self._err_fn(self.t('title_error'), self.t('err_enable_adb', e=e))
            return
        self.adb_turned_on = True
        self._log(self.t('log_adb_enabled', path=BLUESTACKS_CONF + '.arkysuite.bak'), 'done')
        self.find_window()

    def ready_emulator(self):
        """Kiểm tra giả lập trước khi chạy (sau khi find_window() đã trả về True): game đang mở và màn hình 16:9."""
        w, h = self.window.size
        if not self.window.game_open():
            self._err_fn(self.t('title_error'), self.t('err_emu_no_game', name=self.window.emulator))
            return False
        if not w or abs(w / h - 16 / 9) > 0.02:
            self._err_fn(self.t('title_error'), self.t('err_emu_ratio', w=w, h=h))
            return False
        return True

    def not_found_error_key(self):
        if not self.emulator_mode():
            return 'err_no_window'
        return {'adb_off_bluestacks': 'err_emu_adb_off',
                'adb_preferred_missing': 'err_emu_preferred_missing'}.get(self.window.problem, 'err_emu_none')

    # ------------------------------------------------------------ bảo mật serial trong báo lỗi
    def remember_devices(self):
        w = self.emu_window
        found = {s for _, s in w.devices} | {w.serial, w.wanted}
        self._seen_serials = self._seen_serials | {s for s in found if s and device_text(s) != s}

    def hide_devices(self, text):
        w = self.emu_window
        seen = self._seen_serials | {s for _, s in w.devices} | {w.serial, w.wanted}
        for serial in sorted(seen, key=lambda s: -len(s or '')):
            if serial and device_text(serial) != serial:
                text = re.sub(rf'(?<![\w.:-]){re.escape(serial)}(?![\w.:-])', '<device>', text)
        return ADB_DEVICE.sub(lambda m: m.group(1) + device_text(m.group(2)) + m.group(3), text)

    def close(self):
        self.emu_window.close()
