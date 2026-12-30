import csv
import ctypes
import json
import os
import sys
import time
import tkinter as tk

import win32gui

from _common import shop, pump, report, ui_data
import app
import i18n
from fakes import look_checks
from ui_style import COL_GAP


class FakeBot:
    def __init__(self, window, limits, targets, **kw):
        self.kw, self.logfile = kw, os.path.join(shop.LOGS, 'header.log')
        self.stats = shop.Stats()
        self.failed = False
        self.thread = None

    def start(self):
        pass

    def stop(self):
        pass

    pause_requested = False

    def pause(self):
        self.pause_requested = True

    def resume(self):
        self.pause_requested = False


def emulator_freeze_check():
    """The Game status line must not request its own width, or root.update() may never return."""
    ui_data({'language': 'en', 'theme': 'light', 'source': 'emulator'})
    root = tk.Tk()
    scaling = root.tk.call('tk', 'scaling')
    root.tk.call('tk', 'scaling', 2.0)
    root.attributes('-alpha', 0.01)
    a = app.App(root)
    try:
        end = time.time() + 5
        while a.emu.searching and time.time() < end:
            pump(a.root, 0.05)
        a.lang_box.current(list(i18n.LANGUAGES).index('vi'))
        a.on_language_selected()
        a.root.update()
        text = a.emu.win_label.cget('text')
        return [('150 %, Giả lập, đổi en -> vi: không đứng giao diện, dòng Game đổi chữ',
                 a.emu.win_label.cget('width') == 1 and text == '● Chưa kết nối được qua ADB', text)]
    finally:
        # Cancel timers without deleting callbacks owned by child widgets.
        for job in a.root.tk.call('after', 'info'):
            a.root.tk.call('after', 'cancel', job)
        a.root.tk.call('tk', 'scaling', scaling)
        a.on_close()


def show_run(a):
    stats = shop.Stats()
    stats.refreshes, stats.skystone_spent, stats.bought['friendship'] = 4, 12, 2
    a.run_limits = shop.Limits(max_refreshes=10)
    a.render_stats(stats)
    a.root.update()


def main():
    results = []
    default_root = tk._default_root
    results += emulator_freeze_check()
    ui_data({'language': 'vi', 'theme': 'light', 'limits': {'max_refreshes': 10}})
    os.makedirs(shop.LOGS)
    with open(os.path.join(shop.LOGS, 'history.csv'), 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['a'] * 9)
        w.writerow(['2026-11-14 18:20:01', '4.2', '10', '30', '2500000', '1', '0', '6', 'Đã đủ 10 lần refresh.'])
    real_bot, real_sound = app.ShopBot, app.play_sound
    sounds = []
    app.ShopBot = FakeBot
    app.play_sound = lambda ok: sounds.append(ok)
    owner = tk.Tk()
    owner.withdraw()
    game = tk.Toplevel(owner)
    game.title('fake game')
    game.geometry('900x600+40+40')
    game.update()
    hwnd = ctypes.windll.user32.GetParent(game.winfo_id())
    real_find, real_needs_admin = app.GameWindow.find, app.GameWindow.needs_admin
    app.GameWindow.find = lambda self: setattr(self, 'hwnd', hwnd) or True
    app.GameWindow.needs_admin = lambda self: False
    real_boxes = app.messagebox.showerror, app.messagebox.askyesno

    def no_dialog(*a, **k):
        raise AssertionError(f'hộp thoại không mong đợi: {a}')
    app.messagebox.showerror = app.messagebox.askyesno = no_dialog
    try:
        a = app.App()
        pump(a.root)
        results += look_checks(a, a.skin.px(COL_GAP), lambda: show_run(a))
        a.render_stats(None)
        pump(a.root)

        icon = lambda: str(a.theme_btn.cget('image')[0])
        sym = icon()
        a.toggle_theme()
        pump(a.root)
        results.append(('nút mặt trăng -> nền Tối, nút thành mặt trời',
                        sym.endswith('icon_moon') and a.theme_var.get() == 'dark' and icon().endswith('icon_sun')
                        and a.root.cget('bg') == app.PALETTES['dark']['bg'], f'{sym} -> {icon()}'))
        a.toggle_theme()
        results.append(('bấm lần nữa -> về Sáng', a.theme_var.get() == 'light' and a.root.cget('bg') == app.PALETTES['light']['bg'],
                        ''))

        results.append(('chạy riêng -> có ô Ngôn ngữ', a.lang_box.master.winfo_manager() == 'pack', a.lang_box.master.winfo_manager()))
        a.lang_box.current(list(i18n.LANGUAGES).index('en'))
        a.on_language_selected()
        results.append(('đổi sang English -> tab và trạng thái đổi theo',
                        a.tabs.tab(0, 'text') == 'Log' and 'Not started' in a.status_label.cget('text'),
                        a.tabs.tab(0, 'text')))
        a.lang_box.current(list(i18n.LANGUAGES).index('vi'))
        a.on_language_selected()

        rows = a.history.get_children()
        values = a.history.item(rows[0], 'values') if rows else ()
        a.history.selection_set(rows[0])
        pump(a.root)
        results.append(('bảng lịch sử đọc history.csv, vàng rút gọn, chọn dòng -> hiện lý do',
                        len(rows) == 1 and values[0] == '2026-11-14 18:20' and values[4] == '2.5M'
                        and a.history_reason.cget('text') == 'Đã đủ 10 lần refresh.', str(values)))

        hist_csv = os.path.join(shop.LOGS, 'history.csv')
        saved_csv = open(hist_csv, encoding='utf-8-sig').read()
        with open(hist_csv, 'w', newline='', encoding='utf-8-sig') as f:
            csv.writer(f).writerow(['a'] * 9)
        a.load_history()
        pump(a.root)
        pal = app.PALETTES[a.theme_var.get()]
        empty = (a.history_totals.winfo_manager(), a.history_empty.winfo_manager(), a.history_empty.cget('text'),
                 a.style.lookup('Empty.TLabel', 'background'), a.style.lookup('Empty.TLabel', 'foreground'),
                 a.history_reason.cget('text'))
        with open(hist_csv, 'w', newline='', encoding='utf-8-sig') as f:
            f.write(saved_csv)
        a.load_history()
        pump(a.root)
        slaves = a.history_totals.master.pack_slaves()
        results.append(('lịch sử trống -> ẩn dòng tổng, chữ mờ giữa bảng; có lần chạy -> dòng tổng trên bảng, chữ ẩn',
                        empty == ('', 'place', 'Chưa có lần chạy nào. Chạy xong, kết quả sẽ hiện ở đây.', pal['panel'],
                                  pal['muted'], '')
                        and a.history_empty.winfo_manager() == '' and a.history_totals in slaves
                        and slaves.index(a.history_totals) < slaves.index(a.history_scroll)
                        and len(a.history.get_children()) == 1, f'{empty} {a.history_empty.winfo_manager()!r}'))

        panes = [str(a.root.nametowidget(tab).cget('style')) for tab in a.tabs.tabs()]
        results.append(('Nhật ký và Lịch sử là khung bo góc của Skin, notebook không vẽ viền riêng',
                        panes[:2] == ['Pane.TFrame'] * 2 and 'Notebook.client' not in str(a.style.layout('TNotebook')), str(panes)))
        prev_tab = a.tabs.select()
        a.tabs.select(0)
        pump(a.root)
        log_pane = a.root.nametowidget(a.tabs.tabs()[0])
        log_y, log_h = log_pane.winfo_rooty(), log_pane.winfo_height()
        a.tabs.select(2)
        pump(a.root)
        cards = (a.planner.grid_slaves(row=0, column=0)[0], a.planner.grid_slaves(row=0, column=1)[0])
        card_geo = [(c.winfo_rooty(), c.winfo_height()) for c in cards]
        a.tabs.select(prev_tab)
        pump(a.root)
        results.append(('Kế hoạch triệu hồi: hai thẻ bằng mép trên và chiều cao với tab Nhật ký',
                        card_geo == [(log_y, log_h)] * 2, f'log={(log_y, log_h)} cards={card_geo}'))
        results.append(('thanh tiến trình: nền style = màu nền sau thanh (góc bo tròn không lộ màu nhấn)',
                        a.style.lookup('Run.Horizontal.TProgressbar', 'background') == pal['bg'],
                        a.style.lookup('Run.Horizontal.TProgressbar', 'background')))
        pads = [str(a.style.lookup('TNotebook.Tab', 'padding', state)) for state in ([], ['selected'], ['active'])]
        results.append(('tab đang chọn cùng padding với tab thường (chữ không nhảy)', len(set(pads)) == 1, str(pads)))
        indent = app.tkfont.Font(font=a.log_box.cget('font')).measure('00:00:00  ')
        margins = {tag: str(a.log_box.tag_cget(tag, 'lmargin2')) for tag in app.LOG_COLORS}
        results.append(('nhật ký: mọi loại dòng thụt dòng sau bằng phần giờ', indent > 0
                        and set(margins.values()) == {str(indent)}, f'{indent} {margins}'))

        opened = a.advanced.opened
        if not opened:
            a.advanced.toggle()
        pump(a.root)
        try:
            def right(w):
                return w.winfo_rootx() + w.winfo_width()
            body_x, frame_x = a.advanced.body.winfo_rootx(), a.advanced.frame.winfo_rootx()
            controls = [w for w in (a.hotkey_btn,) if w.winfo_ismapped()]
            combos = [w for w in a.advanced.body.winfo_children() if w.winfo_class() == 'TCombobox']
            sub = [k for w in a.advanced.body.winfo_children() for k in w.winfo_children()]
            edges = {right(w) for w in controls}
            results.append(('Nâng cao: là thẻ riêng thẳng mép trái; nút Phím tắt dừng sát mép phải; '
                            'không còn ô Ngôn ngữ hay Cỡ game trong Nâng cao',
                            a.advanced.frame.master is a.advanced.frame.master and not hasattr(a.advanced, 'info')
                            and body_x > frame_x and len(controls) == 1 and len(edges) == 1
                            and right(a.advanced.body) - max(edges) <= 2
                            and a.lang_box.winfo_ismapped() and a.lang_box.master is not a.advanced.body
                            and not hasattr(a, 'size_box') and not combos
                            and not any(w.winfo_class() == 'TLabel' and w.cget('text') in ('Cỡ game', 'Game size')
                                        for w in sub)
                            and not hasattr(a, 'diag_var')
                            and 'Lưu ảnh chẩn đoán' not in [w.cget('text') for w in a.advanced.body.winfo_children()
                                                            if w.winfo_class() == 'TCheckbutton']
                            and not hasattr(a, 'apply_tip') and not hasattr(a, 'apply_window_size'),
                            f'thân {body_x} / thẻ {frame_x}, mép {sorted(edges)} / thân {right(a.advanced.body)}, '
                            f'{[w.winfo_class() for w in sub]}'))
            opt_head = a.options_help_btn.master
            opt_kids = opt_head.pack_slaves()
            opt_body = opt_head.master.winfo_children()[1]
            offset_row = next(w for w in opt_body.winfo_children()
                              if w.winfo_class() == 'TCheckbutton' and w.cget('text') == 'Vị trí bấm ngẫu nhiên')
            shown, real_help = [], app.show_help
            app.show_help = lambda widget, colors, title, *words: shown.append(title)
            try:
                state = a.advanced.opened
                a.options_help_btn.invoke()
                pump(a.root)
            finally:
                app.show_help = real_help
            results.append(('Tuỳ chọn: ⓘ ngay sau tiêu đề; dòng "Vị trí bấm ngẫu nhiên" nằm trong Tuỳ chọn; bấm ⓘ hiện giải thích, '
                            'không gập / mở Nâng cao',
                            a.options_help_btn is not None and len(opt_kids) >= 2 and opt_kids[1] is a.options_help_btn
                            and offset_row.master is opt_body and not hasattr(a, 'info_button')
                            and len(shown) == 1 and a.advanced.opened == state,
                            f'{[w.winfo_class() for w in opt_kids]} {shown} {state}->{a.advanced.opened}'))
            a.source_var.set('emulator')
            a.emu.show_source()
            a.fit_window()
            pump(a.root)
            try:
                adb_w, key_w = a.emu.adb_entry.winfo_width(), a.hotkey_btn.winfo_width()
                results.append(('Nâng cao (Giả lập): ô Địa chỉ ADB và nút Phím tắt dừng cùng bề rộng',
                                adb_w > 0 and adb_w == key_w, f'adb={adb_w} hotkey={key_w}'))
            finally:
                a.source_var.set('steam')
                a.emu.show_source()
                a.fit_window()
                pump(a.root)
        finally:
            if not opened:
                a.advanced.toggle()
            pump(a.root)

        def plan_lines():
            pump(a.root)
            order = list(a.planner.lines)
            shown = [k for k in order if a.planner.lines[k].winfo_manager()]
            blank = [k for k in shown if not a.planner.lines[k].cget('text')]
            by_y = sorted(shown, key=lambda k: a.planner.lines[k].winfo_rooty())
            return shown, blank, by_y
        wanted_before = a.planner.vars['covenant_wanted'].get()
        a.planner.recalculate()
        first = plan_lines()
        a.planner.vars['covenant_wanted'].set('605')
        a.target_vars['covenant'].set(False)
        a.planner.recalculate()
        warned = plan_lines()
        a.target_vars['covenant'].set(True)
        a.planner.vars['covenant_wanted'].set(wanted_before)
        a.planner.recalculate()
        results.append(('Kế hoạch: chỉ xếp các dòng có chữ, theo thứ tự cố định, "Tỉ lệ" cuối',
                        first[2][-1] == 'rates' and not first[1] and 'sky' not in first[0] and first[2] == first[0]
                        and warned[2][-1] == 'rates' and 'warn' in warned[0] and not warned[1]
                        and warned[2] == warned[0] and plan_lines() == first, f'{first} | {warned}'))

        marks, real_schedule = [], a.planner.schedule
        a.planner.schedule = lambda: marks.append(a.planner.ticked().get('friendship')) or real_schedule()
        try:
            before = a.planner.ticked()
            a.target_vars['friendship'].set(False)
            after = a.planner.ticked()
            a.target_vars['friendship'].set(True)
        finally:
            del a.planner.schedule
        pump(a.root, 0.5)
        results.append(('bỏ tích Friendship -> planner thấy qua ticked() và được hẹn tính lại (schedule)',
                        before == {'covenant': True, 'mystic': True, 'friendship': True}
                        and after == {'covenant': True, 'mystic': True, 'friendship': False} and marks == [False, True],
                        f'{before} -> {after}, schedule: {marks}'))

        results.append(('900x600 cần đổi, 1280x720 / 1366x768 thì không',
                        app.needs_resize(900, 600) and not app.needs_resize(1280, 720)
                        and not app.needs_resize(1366, 768) and not app.needs_resize(960, 540)
                        and app.needs_resize(901, 507), ''))
        results.append(('Mục Nâng cao: "Tự mở lại game" mặc định tắt', not a.restore_var.get(),
                        str(a.restore_var.get())))
        game.iconify()
        pump(game)
        a.restore_var.set(False)
        ok = a.ensure_game_size()
        pump(game)
        results.append(('game thu nhỏ + đã tắt "tự mở lại" -> không mở lại, vẫn cho chạy',
                        ok and win32gui.IsIconic(hwnd), f'iconic={win32gui.IsIconic(hwnd)}'))
        a.restore_var.set(True)
        ok = a.ensure_game_size()
        pump(game)
        size = tuple(win32gui.GetClientRect(hwnd)[2:])
        results.append(('game thu nhỏ, 900x600 -> mở lại và tự đổi thành 960x540 (auto_size của 900)', ok and size == (960, 540)
                        and not win32gui.IsIconic(hwnd), str(size)))
        class FakeWin:
            def __init__(self, hwnd):
                self.hwnd, self.calls = hwnd, []

            def minimized(self):
                return False

            def set_client_size(self, w, h, shrink=False):
                self.calls.append((w, h, shrink))
                return None

            def content_width(self):
                return 1280
        real_win, real_app_find, real_client, real_emu = a.window, a.find_window, win32gui.GetClientRect, a.emulator_mode
        fake = a.window = FakeWin(hwnd)
        a.find_window = lambda: None
        a.emulator_mode = lambda: False
        try:
            for cw, ch in ((800, 600), (1500, 900), (1280, 720)):
                win32gui.GetClientRect = lambda h, cw=cw, ch=ch: (0, 0, cw, ch)
                a.ensure_game_size()
            a.emulator_mode = lambda: True
            win32gui.GetClientRect = lambda h: (0, 0, 800, 600)
            emu_ok = a.ensure_game_size()
        finally:
            a.window, a.find_window, win32gui.GetClientRect, a.emulator_mode = real_win, real_app_find, real_client, real_emu
        results.append(('ensure_game_size: 800x600 -> set_client_size(960, 540, shrink=True); 1500x900 -> (1488, 837); '
                        '1280x720 không đổi; giả lập không đổi gì',
                        fake.calls == [(960, 540, True), (1488, 837, True)] and emu_ok, str(fake.calls)))
        results.append(('tự mở lại game -> nhật ký ghi một dòng', a.log_box.get('1.0', 'end').count(i18n.t('log_restored')) == 1,
                        a.log_box.get('1.0', 'end')[-200:]))

        scans, real_scan = [], app.scan_once
        app.scan_once = lambda win, **kw: scans.append((win, kw)) or 'ok'
        try:
            for on in (True, False):
                a.restore_var.set(on)
                a.scan()
                pump(a.root, 0.4)
        finally:
            app.scan_once = real_scan
            a.restore_var.set(True)
        results.append(('Quét thử Steam: truyền đúng công tắc "Tự mở lại" + nhật ký xuống scan_once',
                        [kw.get('auto_restore') for _, kw in scans] == [True, False]
                        and all(win is a.steam_window and callable(kw.get('log')) for win, kw in scans)
                        and not a.scanning, str([kw.get('auto_restore') for _, kw in scans])))

        a.tap_delay_var.set(True)
        a.start()
        with open(a.bot.logfile, encoding='utf-8') as f:
            header = f.readline()
        results.append(('Bắt đầu: dòng đầu của log có phiên bản, múi giờ, game và mọi cài đặt của lần chạy',
                        all(s in header for s in (f'[INFO] Arkysuite {app.VERSION} (source) | Tool: Secret Shop | Device: Windows ',
                                                  ' | Game: ', ' | Time zone: UTC', ' | Language: vi | Settings: source=',
                                                  'targets.mystic=', 'limits.max_refreshes=', 'tap_delay=true', 'tap_offset=')),
                        header.strip()))
        pump(a.root)
        saved = json.load(open(app.SETTINGS, encoding='utf-8'))
        results.append(('bấm Bắt đầu -> tự lưu cài đặt (gồm tuỳ chọn mới)',
                        saved.get('tap_delay') is True and saved.get('hotkey') == 'ctrl+alt+end'
                        and 'tracker' in saved and 'sound' in saved, str({k: saved.get(k) for k in
                                                                          ('tap_delay', 'hotkey', 'sound')})))
        results.append(('bot nhận tuỳ chọn nhịp / vị trí click; ảnh chẩn đoán luôn lưu (không truyền tắt)',
                        a.bot.kw.get('tap_delay') is True and a.bot.kw.get('tap_offset') is False
                        and a.bot.kw.get('diagnostics', True) is True, str(a.bot.kw)))
        results.append(('đang chạy -> thanh theo dõi hiện, cửa sổ chính ẩn',
                        a.tracker is not None and a.tracker.winfo_viewable() and a.root.state() == 'withdrawn',
                        a.root.state()))
        a.bot.stats.refreshes, a.bot.stats.skystone_spent = 4, 12
        a.bot.stats.start = time.time() - 40
        a.bot.stats.bought['friendship'] = 2
        pump(a.root, 0.4)
        parts = {k: lbl.cget('text') for k, lbl in a.tr_items.items()}
        eta = a.tr_time.cget('text')
        results.append(('thanh theo dõi: icon + số món, Skystone 12/30, thời gian đã chạy',
                        parts['friendship'] == '2' and parts['skystone'] == '12/30' and eta == '00:40'
                        and all(str(lbl.cget('image')) for lbl in a.tr_items.values()), f'{parts} {eta}'))
        results.append(('dòng "Hiện có" hiện khi đang chạy, có icon vàng / Skystone',
                        a.now_frame.winfo_manager() == 'pack' and str(a.now_gold.cget('image'))
                        and str(a.now_sky.cget('image')), ''))
        results.append(('thẻ số liệu + tiến độ', a.card_values['sky'].cget('text') == '12 / 30'
                        and a.card_values['friendship'].cget('text') == '2'
                        and abs(float(a.progress.cget('value')) - 0.4) < 0.01, a.progress_label.cget('text')))
        a.bot.stats.status = 'pointer'
        pump(a.root, 0.35)
        results.append(('chuột trên game -> nhãn "Đang tạm dừng" (1-2 chữ), lý do ở dòng tiến độ',
                        a.status_label.cget('text') == a.tr_status.cget('text') == '● Đang tạm dừng'
                        and a.progress_label.cget('text') == 'Chuột đang di chuyển trên game.',
                        f"{a.tr_status.cget('text')} / {a.progress_label.cget('text')}"))
        a.bot.stats.status = None
        a.hide_tracker()
        pump(a.root)
        results.append(('nút mở rộng -> hiện lại cửa sổ chính, bot vẫn chạy',
                        a.tracker is None and a.root.state() == 'normal' and a.bot is not None, a.root.state()))
        a.show_tracker()
        pump(a.root)

        a.log('12:00:00 Đã mua Friendship Points (lần thứ 2).', 'buy')
        tags = a.log_box.tag_names('end-2l linestart')
        results.append(('dòng nhật ký: giờ màu xám, nội dung theo loại',
                        'time' in tags and 'buy' in a.log_box.tag_names('end-2l lineend -2c'), str(tags)))

        a.pause_btn.invoke()
        pump(a.root, 0.3)
        pausing = (a.bot.pause_requested, a.pause_btn.cget('text'), str(a.tr_pause.cget('image')[0]), a.tr_status.cget('text'))
        a.bot.stats.status = 'paused'
        pump(a.root, 0.35)
        paused_text = a.tr_status.cget('text')
        a.tr_pause.invoke()
        a.bot.stats.status = None
        pump(a.root, 0.35)
        results.append(('Tạm dừng -> nút thành "Chạy tiếp", trạng thái "Sắp tạm dừng" rồi "Đang tạm dừng"; bấm ▶ -> chạy tiếp',
                        pausing[:2] == (True, 'Chạy tiếp') and pausing[2].endswith('icon_play') and 'Sắp tạm dừng' in pausing[3]
                        and 'Đang tạm dừng' in paused_text and not a.bot.pause_requested
                        and a.pause_btn.cget('text') == 'Tạm dừng' and 'Đang chạy' in a.tr_status.cget('text'),
                        f'{pausing} | {paused_text}'))

        a.tr_stop.invoke()
        a.q.put(('hotkey', None))
        pump(a.root, 0.4)
        lines = a.log_box.get('1.0', 'end').count(i18n.t('log_stopping'))
        results.append(('bấm Dừng nhiều lần -> 1 dòng "Đang dừng", nút Dừng của thanh theo dõi bị khoá',
                        lines == 1 and str(a.tr_stop.cget('state')) == 'disabled', f'{lines} dòng'))

        a.bot.failed = True
        a.q.put(('finish', 'LỖI: x'))
        pump(a.root, 0.5)
        results.append(('sau khi dừng không còn "còn ~..." trên dòng tiến độ',
                        'còn ~' not in a.progress_label.cget('text') and 'ước tính' not in a.progress_label.cget('text'),
                        a.progress_label.cget('text')))
        results.append(('bot dừng -> đóng thanh theo dõi, hiện cửa sổ chính, âm báo lỗi',
                        a.bot is None and a.tracker is None and a.root.state() == 'normal' and sounds == [False]
                        and 'lỗi' in a.status_label.cget('text').lower(), f'{sounds} {a.status_label.cget("text")}'))
        results.append(('ô cài đặt mở lại sau khi dừng', str(a.limit_entries['max_refreshes'].cget('state')) == 'normal'
                        and str(a.hotkey_btn.cget('state')) == 'normal', ''))

        a.capture_hotkey()

        class Ev:
            def __init__(self, keysym, state):
                self.keysym, self.state = keysym, state
        a.on_hotkey_key(Ev('Control_L', 0x4))
        waiting = a.capturing_hotkey
        a.on_hotkey_key(Ev('F8', 0))
        results.append(('đổi phím tắt: nhấn Ctrl (chờ) rồi F8 -> F8', waiting and a.hotkey == 'f8'
                        and a.hotkey_btn.cget('text') == 'F8' and not a.capturing_hotkey, a.hotkey_btn.cget('text')))
        a.capture_hotkey()
        a.on_hotkey_key(Ev('s', 0))
        results.append(('phím S không có Ctrl/Alt -> không nhận, giữ F8', a.hotkey == 'f8', a.hotkey))
        a.capture_hotkey()
        a.on_hotkey_key(Ev('Escape', 0))
        results.append(('Esc -> huỷ', a.hotkey == 'f8' and not a.capturing_hotkey, ''))

        a.sound_var.set(False)
        a.tracker_var.set(False)
        a.start()
        pump(a.root)
        no_tracker = a.tracker is None and a.root.state() == 'normal'
        a.q.put(('finish', 'ok'))
        pump(a.root, 0.5)
        results.append(('tắt thanh theo dõi / âm báo -> không hiện, không kêu', no_tracker and sounds == [False]
                        and a.status_label.cget('text').endswith('Đã xong'), a.status_label.cget('text')))

        a.sound_var.set(True)
        heard = []
        for user_stop in (True, False):
            del sounds[:]
            a.start()
            pump(a.root)
            if user_stop:
                a.stop()
            a.q.put(('finish', 'ok'))
            pump(a.root, 0.5)
            heard.append(list(sounds))
        results.append(('tự bấm Dừng rồi bot dừng không lỗi -> không kêu; chạy xong bình thường -> âm xong',
                        heard == [[], [True]] and a.bot is None, str(heard)))
        a.sound_var.set(False)

        errors = []
        app.GameWindow.find = lambda self: setattr(self, 'hwnd', hwnd) or setattr(self, 'count', 2) or True
        app.messagebox.showerror = lambda title, msg, **k: errors.append(msg)
        a.start()
        results.append(('2 cửa sổ game -> báo lỗi, không chạy; dòng trạng thái cửa sổ báo đỏ',
                         a.bot is None and errors == [i18n.t('err_many_windows', n=2)]
                         and '2' in a.win_label.cget('text'), f'{errors} {a.win_label.cget("text")}'))
        app.messagebox.showerror = no_dialog

        a.lang_box.current(list(i18n.LANGUAGES).index('en'))
        a.on_language_selected()
        look = lambda key: (a.bar.tips[key].text, str(a.bar.buttons[key].cget('style')),
                            str(a.bar.buttons[key].cget('image')[0]))
        for key, name, want in (
                ('sound', 'âm báo', [('Turn off sound alerts (run ended, waiting for you)', 'On.Icon.TButton', 'icon_bell_on'),
                                     ('Turn on sound alerts (run ended, waiting for you)', 'Icon.TButton', 'icon_bell_off_off')]),
                ('pin', 'ghim game', [('Stop keeping the game window on top', 'On.Icon.TButton', 'icon_pin_on'),
                                      ('Keep the game window on top', 'Icon.TButton', 'icon_pin_off_off')]),
                ('theme', 'màu nền', [('Switch to the light theme', 'Icon.TButton', 'icon_sun'),
                                      ('Switch to the dark theme', 'Icon.TButton', 'icon_moon')])):
            got = []
            for _ in want:
                a.bar.buttons[key].invoke()
                got.append(look(key))
            results.append((f'nút {name}: bấm 2 lần -> chú thích nói việc sẽ làm khi bấm, nút bật có nền tím nhạt, đúng biểu tượng',
                            all(tip == w[0] and style == w[1] and image.endswith(w[2])
                                for (tip, style, image), w in zip(got, want)), str(got)))
        a.lang_box.current(list(i18n.LANGUAGES).index('vi'))
        a.on_language_selected()
        tips = tuple(a.bar.tips[key].text for key in ('sound', 'pin', 'theme'))
        for key in ('sound', 'pin', 'theme'):
            a.bar.buttons[key].invoke()
        tips += tuple(a.bar.tips[key].text for key in ('sound', 'pin', 'theme'))
        results.append(('tiếng Việt: chú thích theo trạng thái lúc này (âm báo tắt, chưa ghim, nền Sáng; rồi bật cả 3)',
                        tips == ('Bật âm báo (chạy xong, đang chờ bạn)', 'Ghim cửa sổ game lên trên cùng', 'Chuyển sang nền tối',
                                 'Tắt âm báo (chạy xong, đang chờ bạn)', 'Bỏ ghim cửa sổ game', 'Chuyển sang nền sáng'),
                        str(tips)))
        a.on_close()
    finally:
        app.ShopBot, app.play_sound = real_bot, real_sound
        app.GameWindow.find, app.GameWindow.needs_admin = real_find, real_needs_admin
        app.messagebox.showerror, app.messagebox.askyesno = real_boxes
        owner.destroy()
    results.append(('không để lại cửa sổ Tk mặc định thừa cho các module chạy sau (cùng tiến trình run_tests.py)',
                    tk._default_root is default_root, repr(tk._default_root)))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
