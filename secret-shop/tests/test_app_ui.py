"""Giao diện mới: đổi màu nền / ngôn ngữ, tự đổi cửa sổ game về 16:9, chạy -> thanh theo dõi -> xong,
nhật ký tô màu, bảng lịch sử, đổi phím tắt, tự lưu khi bấm Bắt đầu, chú thích và nút bật của 4 nút góc trên.
Không bao giờ chạy bot thật."""
import csv
import ctypes
import json
import os
import sys
import time
import tkinter as tk

import win32gui

from _common import e7bot, pump, report, ui_data
import app
import i18n


class FakeBot:
    """Thay ShopBot: không chụp / bấm gì vào game."""
    def __init__(self, window, limits, targets, **kw):
        self.kw = kw
        self.stats = e7bot.Stats()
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


def main():
    results = []
    default_root = tk._default_root     # cửa sổ Tk mặc định lúc bắt đầu (chạy riêng: None), so lại ở cuối main()
    ui_data({'language': 'vi', 'theme': 'light', 'limits': {'max_refreshes': 10}})
    os.makedirs(e7bot.LOGS)
    with open(os.path.join(e7bot.LOGS, 'history.csv'), 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['a'] * 9)
        w.writerow(['2026-11-14 18:20:01', '4.2', '10', '30', '2500000', '1', '0', '6', 'Đã đủ 10 lần refresh.'])
    real_bot, real_sound = app.ShopBot, app.play_sound
    sounds = []
    app.ShopBot = FakeBot
    app.play_sound = lambda ok: sounds.append(ok)
    # Cửa sổ game giả có master riêng, test tự đóng: tk.Toplevel() không có master tự tạo một cửa sổ Tk mặc định không
    # ai đóng, còn sống suốt các module chạy sau trong cùng tiến trình run_tests.py (đã làm hỏng một test của planner)
    owner = tk.Tk()
    owner.withdraw()                    # chỉ làm master, không cần hiện
    game = tk.Toplevel(owner)
    game.title('fake game')
    game.geometry('900x600+40+40')                 # không phải 16:9 -> tool phải tự đổi
    game.update()
    hwnd = ctypes.windll.user32.GetParent(game.winfo_id())
    # Mọi lần "tìm cửa sổ game" đều trỏ vào cửa sổ giả: không bao giờ đụng tới game thật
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

        # màu nền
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

        # ngôn ngữ (tool chạy riêng: có ô Ngôn ngữ trong Nâng cao; trong cửa sổ chung thì đổi ở menu dưới Arky)
        results.append(('chạy riêng -> có ô Ngôn ngữ', a.lang_box.master.winfo_manager() == 'pack', a.lang_box.master.winfo_manager()))
        a.lang_box.current(list(i18n.LANGUAGES).index('en'))
        a.on_language_selected()
        results.append(('đổi sang English -> tab và trạng thái đổi theo',
                        a.tabs.tab(0, 'text') == 'Log' and 'Not started' in a.status_label.cget('text'),
                        a.tabs.tab(0, 'text')))
        a.lang_box.current(list(i18n.LANGUAGES).index('vi'))
        a.on_language_selected()

        # lịch sử
        rows = a.history.get_children()
        values = a.history.item(rows[0], 'values') if rows else ()
        a.history.selection_set(rows[0])
        pump(a.root)
        results.append(('bảng lịch sử đọc history.csv, vàng rút gọn, chọn dòng -> hiện lý do',
                        len(rows) == 1 and values[0] == '2026-11-14 18:20' and values[4] == '2.5M'
                        and a.history_reason.cget('text') == 'Đã đủ 10 lần refresh.', str(values)))

        # Kế hoạch triệu hồi biết món nào đang được tích mua (vàng cho Friendship): bỏ tích Friendship -> ticked() của
        # planner thấy ngay và planner được hẹn tính lại (schedule); tích lại -> như cũ
        marks, real_schedule = [], a.planner.schedule
        a.planner.schedule = lambda: marks.append(a.planner.ticked().get('friendship')) or real_schedule()
        try:
            before = a.planner.ticked()
            a.target_vars['friendship'].set(False)
            after = a.planner.ticked()
            a.target_vars['friendship'].set(True)
        finally:
            del a.planner.schedule
        pump(a.root, 0.5)                       # lần tính lại đã hẹn chạy xong, không lỗi
        results.append(('bỏ tích Friendship -> planner thấy qua ticked() và được hẹn tính lại (schedule)',
                        before == {'covenant': True, 'mystic': True, 'friendship': True}
                        and after == {'covenant': True, 'mystic': True, 'friendship': False} and marks == [False, True],
                        f'{before} -> {after}, schedule: {marks}'))

        # cửa sổ game không phải 16:9 -> tự đổi về kích thước đang chọn
        results.append(('900x600 cần đổi, 1280x720 / 1366x768 thì không',
                        app.needs_resize(900, 600) and not app.needs_resize(1280, 720)
                        and not app.needs_resize(1366, 768) and not app.needs_resize(960, 540)
                        and app.needs_resize(901, 507), ''))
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
        results.append(('game thu nhỏ, 900x600 -> mở lại và tự đổi thành 1280x720', ok and size == (1280, 720)
                        and not win32gui.IsIconic(hwnd), str(size)))
        results.append(('tự mở lại game -> nhật ký ghi một dòng', a.log_box.get('1.0', 'end').count(i18n.t('log_restored')) == 1,
                        a.log_box.get('1.0', 'end')[-200:]))

        # Quét thử trên Steam: bot của lần quét theo đúng công tắc "Tự mở lại" như khi Bắt đầu (game bị thu nhỏ giữa lúc
        # quét: bật -> mở lại, tắt -> không mở); scan_once giả, không quét gì
        scans, real_scan = [], app.scan_once
        app.scan_once = lambda win, **kw: scans.append((win, kw)) or 'ok'
        try:
            for on in (True, False):
                a.restore_var.set(on)
                a.scan()
                pump(a.root, 0.4)               # luồng quét giả xong, hàng đợi trả 'scan_done'
        finally:
            app.scan_once = real_scan
            a.restore_var.set(True)
        results.append(('Quét thử Steam: truyền đúng công tắc "Tự mở lại" + nhật ký xuống scan_once',
                        [kw.get('auto_restore') for _, kw in scans] == [True, False]
                        and all(win is a.steam_window and callable(kw.get('log')) for win, kw in scans)
                        and not a.scanning, str([kw.get('auto_restore') for _, kw in scans])))

        # bấm Bắt đầu -> tự lưu, thanh theo dõi hiện, cửa sổ chính ẩn
        a.tap_delay_var.set(True)
        a.start()
        pump(a.root)
        saved = json.load(open(app.SETTINGS, encoding='utf-8'))
        results.append(('bấm Bắt đầu -> tự lưu cài đặt (gồm tuỳ chọn mới)',
                        saved.get('tap_delay') is True and saved.get('hotkey') == 'ctrl+alt+end'
                        and 'tracker' in saved and 'sound' in saved, str({k: saved.get(k) for k in
                                                                          ('tap_delay', 'hotkey', 'sound')})))
        results.append(('bot nhận tuỳ chọn nhịp / vị trí click', a.bot.kw.get('tap_delay') is True
                        and a.bot.kw.get('tap_offset') is False, str(a.bot.kw)))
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
        results.append(('chuột trên game -> trạng thái "Tạm dừng"', 'Tạm dừng' in a.status_label.cget('text')
                        and 'Tạm dừng' in a.tr_status.cget('text'), a.tr_status.cget('text')))
        a.bot.stats.status = None
        a.hide_tracker()
        pump(a.root)
        results.append(('nút mở rộng -> hiện lại cửa sổ chính, bot vẫn chạy',
                        a.tracker is None and a.root.state() == 'normal' and a.bot is not None, a.root.state()))
        a.show_tracker()
        pump(a.root)

        # nhật ký tô màu
        a.log('[12:00:00] Đã mua Friendship Points (lần thứ 2).', 'buy')
        tags = a.log_box.tag_names('end-2l linestart')
        results.append(('dòng nhật ký: giờ màu xám, nội dung theo loại',
                        'time' in tags and 'buy' in a.log_box.tag_names('end-2l lineend -2c'), str(tags)))

        # Tạm dừng / Chạy tiếp (nút chính và nút trên thanh theo dõi)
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

        # bấm Dừng nhiều lần (nút trên thanh theo dõi + phím tắt) -> chỉ dừng 1 lần, nút Dừng bị khoá
        a.tr_stop.invoke()
        a.q.put(('hotkey', None))
        pump(a.root, 0.4)
        lines = a.log_box.get('1.0', 'end').count(i18n.t('log_stopping'))
        results.append(('bấm Dừng nhiều lần -> 1 dòng "Đang dừng", nút Dừng của thanh theo dõi bị khoá',
                        lines == 1 and str(a.tr_stop.cget('state')) == 'disabled', f'{lines} dòng'))

        # bot dừng do lỗi -> thanh theo dõi đóng, âm báo lỗi, trạng thái lỗi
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

        # đổi phím tắt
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

        # tắt âm báo
        a.sound_var.set(False)
        a.tracker_var.set(False)
        a.start()
        pump(a.root)
        no_tracker = a.tracker is None and a.root.state() == 'normal'
        a.q.put(('finish', 'ok'))
        pump(a.root, 0.5)
        results.append(('tắt thanh theo dõi / âm báo -> không hiện, không kêu', no_tracker and sounds == [False]
                        and a.status_label.cget('text').endswith('Đã xong'), a.status_label.cget('text')))

        # đang mở 2 cửa sổ Epic Seven -> báo lỗi, không chạy
        errors = []
        app.GameWindow.find = lambda self: setattr(self, 'hwnd', hwnd) or setattr(self, 'count', 2) or True
        app.messagebox.showerror = lambda title, msg, **k: errors.append(msg)
        a.start()
        results.append(('2 cửa sổ game -> báo lỗi, không chạy; dòng trạng thái cửa sổ báo đỏ',
                         a.bot is None and errors == [i18n.t('err_many_windows', n=2)]
                         and '2' in a.win_label.cget('text'), f'{errors} {a.win_label.cget("text")}'))
        app.messagebox.showerror = no_dialog

        # 4 nút góc trên (07/12): chú thích nói việc nút sẽ làm khi bấm lúc đó (không tả cả hai trạng thái), nút đang bật
        # tô cả nút màu nhấn, chưa ghim -> đinh ghim gạch chéo. Lúc này: âm báo đã tắt (ở trên), chưa ghim, nền Sáng
        a.lang_box.current(list(i18n.LANGUAGES).index('en'))
        a.on_language_selected()
        look = lambda key: (a.bar.tips[key].text, str(a.bar.buttons[key].cget('style')),
                            str(a.bar.buttons[key].cget('image')[0]))
        for key, name, want in (
                ('sound', 'âm báo', [('Turn off the sound when a run ends', 'On.Icon.TButton', 'icon_bell_on'),
                                     ('Turn on the sound when a run ends', 'Icon.TButton', 'icon_bell_off_off')]),
                ('pin', 'ghim game', [('Stop keeping the game window on top', 'On.Icon.TButton', 'icon_pin_on'),
                                      ('Keep the game window on top', 'Icon.TButton', 'icon_pin_off_off')]),
                ('theme', 'màu nền', [('Switch to the light theme', 'Icon.TButton', 'icon_sun'),
                                      ('Switch to the dark theme', 'Icon.TButton', 'icon_moon')])):
            got = []
            for _ in want:                      # bấm 2 lần: bật rồi tắt (màu nền: Tối rồi Sáng)
                a.bar.buttons[key].invoke()
                got.append(look(key))
            results.append((f'nút {name}: bấm 2 lần -> chú thích nói việc sẽ làm khi bấm, nút bật tô cả nút, đúng biểu tượng',
                            all(tip == w[0] and style == w[1] and image.endswith(w[2])
                                for (tip, style, image), w in zip(got, want)), str(got)))
        a.lang_box.current(list(i18n.LANGUAGES).index('vi'))
        a.on_language_selected()
        tips = tuple(a.bar.tips[key].text for key in ('sound', 'pin', 'theme'))
        for key in ('sound', 'pin', 'theme'):           # bật lại cả 3 rồi đọc chú thích tiếng Việt lúc đang bật
            a.bar.buttons[key].invoke()
        tips += tuple(a.bar.tips[key].text for key in ('sound', 'pin', 'theme'))
        results.append(('tiếng Việt: chú thích theo trạng thái lúc này (âm báo tắt, chưa ghim, nền Sáng; rồi bật cả 3)',
                        tips == ('Bật âm báo khi chạy xong', 'Ghim cửa sổ game lên trên cùng', 'Chuyển sang nền tối',
                                 'Tắt âm báo khi chạy xong', 'Bỏ ghim cửa sổ game', 'Chuyển sang nền sáng'),
                        str(tips)))
        a.on_close()
    finally:
        app.ShopBot, app.play_sound = real_bot, real_sound
        app.GameWindow.find, app.GameWindow.needs_admin = real_find, real_needs_admin
        app.messagebox.showerror, app.messagebox.askyesno = real_boxes
        owner.destroy()                 # đóng cả cửa sổ game giả
    results.append(('không để lại cửa sổ Tk mặc định thừa cho các module chạy sau (cùng tiến trình run_tests.py)',
                    tk._default_root is default_root, repr(tk._default_root)))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
