import ctypes
import json
import os
import sys
import threading
import time
import tkinter as tk

from _common import FakeWindow, e7bot, pump, report, temp_logs, ui_data
import app
import i18n
import ui_style


class FakeBot:
    logfile = os.devnull

    def __init__(self, *a, **k):
        self.stats, self.failed, self.thread, self.pause_requested = e7bot.Stats(), False, None, False

    def start(self):
        pass

    def stop(self):
        pass

    def pause(self):
        self.pause_requested = True

    def resume(self):
        self.pause_requested = False


def main():
    results = []
    default_root = tk._default_root
    i18n.set_language('vi')

    name = f'Local\\E7SecretShop-test-{os.getpid()}'
    first = app.single_instance(name)
    keep = app._INSTANCE_MUTEX
    second = app.single_instance(name, bring_to_front=False)
    results.append(('mở tool lần hai -> không mở thêm (lần đầu được, lần hai không)', first and not second,
                    f'{first} {second}'))
    ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(keep))

    temp_logs()
    win = FakeWindow('epic_seven_1.0.1053/shop_top_after_refresh_1920x1080.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png')
    state = {'min': True}
    real_capture = win.capture
    win.minimized = lambda: state['min']
    win.capture = lambda: None if state['min'] else real_capture()
    seen = []
    bot = e7bot.ShopBot(win, e7bot.Limits(), {'friendship': True}, auto_restore=False, log=lambda *a: None,
                        on_stats=lambda s: seen.append(s.status))
    th = threading.Thread(target=lambda: bot.grab())
    th.start()
    time.sleep(0.8)
    state['min'] = False
    th.join(5)
    results.append(('game thu nhỏ -> trạng thái "Đang chờ: game bị thu nhỏ", mở lại -> hết',
                    seen[:1] == ['wait_minimized'] and seen[-1] is None, str(seen)))

    win = FakeWindow('epic_seven_1.0.1053/shop_top_after_refresh_1920x1080.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png')
    state = {'min': True, 'restored': 0}
    real_capture = win.capture
    win.minimized = lambda: state['min']
    win.capture = lambda: None if state['min'] else real_capture()
    win.restore_no_focus = lambda: state.update(min=False, restored=state['restored'] + 1)
    lines = []
    bot = e7bot.ShopBot(win, e7bot.Limits(), {'friendship': True}, auto_restore=True, log=lambda *a: lines.append(a))
    first = bot.grab() is not None
    state['min'] = True
    second = bot.grab() is not None
    notes = [a for a in lines if a[0].endswith(i18n.t('log_restored'))]
    results.append(('game thu nhỏ, bật tự mở lại -> mở lại, nhật ký ghi một dòng cho mỗi lần mở lại',
                    first and second and state['restored'] == 2 and len(notes) == 2
                    and all(a[1:] == ('warn',) for a in notes), f'{state["restored"]} lần mở, {lines}'))

    bot = e7bot.ShopBot(FakeWindow('epic_seven_1.0.1053/shop_top_after_refresh_1920x1080.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png'), e7bot.Limits(), {'friendship': True},
                        log=lambda *a: None)
    bot.vision.is_shop = lambda img: False
    msgs = {}
    for lang in ('vi', 'en'):
        i18n.set_language(lang)
        try:
            bot.ensure_shop(timeout=0.3)
            msgs[lang] = ''
        except e7bot.BotError as e:
            msgs[lang] = str(e)
    i18n.set_language('vi')
    results.append(('không thấy Secret Shop -> lỗi bảo mở Secret Shop, đóng popup, bấm Bắt đầu lại',
                    'mở Secret Shop trong game, đóng hết popup rồi bấm Bắt đầu lại' in msgs['vi']
                    and 'open the Secret Shop in the game, close all popups, then press Start again' in msgs['en'],
                    str(msgs)))

    ui_data({'language': 'vi', 'limits': {'max_refreshes': 10}})
    owner = tk.Tk()
    owner.withdraw()
    game = tk.Toplevel(owner)
    game.geometry('1280x720+40+40')
    game.update()
    hwnd = ctypes.windll.user32.GetParent(game.winfo_id())
    real = (app.GameWindow.find, app.GameWindow.needs_admin, app.ShopBot, app.messagebox.showerror, app.attention,
            ui_style.animations_on)
    calls = []
    app.attention = lambda hwnd, sound=True: calls.append((hwnd, sound))
    app.GameWindow.find = lambda self: setattr(self, 'hwnd', hwnd) or True
    app.GameWindow.needs_admin = lambda self: False
    app.ShopBot = FakeBot
    errors = []
    app.messagebox.showerror = lambda title, msg, **k: errors.append(msg)
    try:
        a = app.App()
        early = e7bot.Stats()
        early.skystone_spent = 414
        a.run_limits = e7bot.Limits(max_refreshes=334)
        a.render_stats(early)
        pump(a.root)
        early_text = a.card_values['sky'].cget('text')
        seen = set()
        for _ in range(30):
            pump(a.root, 0.02)
            seen.add((a.card_values['sky'].cget('text'), a.root.winfo_width()))
        a.render_stats(None)
        results.append(('ô Skystone vẽ trước khi xếp xong bố cục, cỡ cố định -> chọn đúng "414 / 1,002", không nháy',
                        early_text == '414 / 1,002' and len(seen) == 1, f'{early_text} {seen}'))
        log = a.log_box.get('1.0', 'end')
        results.append(('lần đầu (chưa có lịch sử) -> nhật ký hiện cách bắt đầu', i18n.t('hint_first_run') in log, ''))
        reminder_vi = i18n.t('hint_open_shop')
        results.append(('Secret Shop reminder is the first log line', reminder_vi in log.splitlines()[0], ''))
        guide_vi = i18n.t('hint_first_run')
        a.log(guide_vi)
        before = a.log_box.get('1.0', 'end')
        a.set_language('en')
        reminder_en = i18n.t('hint_open_shop')
        guide_en = i18n.t('hint_first_run')
        english = a.log_box.get('1.0', 'end')
        a.lang_box.current(list(i18n.LANGUAGES).index('vi'))
        a.on_language_selected()
        results.append(('đổi ngôn ngữ hai chiều -> chỉ dịch hướng dẫn ban đầu, giữ giờ và các dòng đã ghi',
                        english == before.replace(reminder_vi, reminder_en, 1).replace(guide_vi, guide_en, 1)
                        and a.log_box.get('1.0', 'end') == before and str(a.log_box.cget('state')) == 'disabled', ''))

        a.set_language('en')
        copied = a.log_view.text()
        a.set_language('vi')
        results.append(('chép nhật ký sau khi đổi ngôn ngữ -> hướng dẫn theo ngôn ngữ mới', copied.startswith(reminder_en),
                        copied[:80]))
        a.clear_log()
        scan = 'Vàng: {} | Skystone: 5\nNửa trên: không thấy'
        for n in (1, 2):
            a.q.put(('scan_done', scan.format(n)))
        a.handle_queue()
        shown = a.log_box.get('1.0', 'end').splitlines()
        a.log('09:00:01 trống 1')
        a.log('09:00:02 trống 2')
        a.log('09:00:03 thường xuyên', 'step')
        tail = a.log_box.get('1.0', 'end-1c').splitlines()[-1]
        results.append(('kết quả Quét thử nhiều dòng không bị gộp; dòng chỉ khác số thì gộp, chép ra vẫn đủ; dòng STEP không hiện',
                        sum('Nửa trên' in line for line in shown) == 2 and sum('Vàng: ' in line for line in shown) == 2
                        and tail == '09:00:02  trống 2 ×2' and a.log_view.text(2) == '09:00:01  trống 1\n09:00:02  trống 2',
                        f'{shown} {tail}'))

        for i in range(80):
            a.log(f'dòng {i}', 'warn')
        pump(a.root)
        bottom = a.log_box.yview()[1]
        a.log_box.yview_moveto(0)
        pump(a.root)
        a.log('dòng mới khi đang đọc ở trên')
        pump(a.root)
        stayed = a.log_box.yview()[0] == 0.0
        a.log_box.yview_moveto(1)
        pump(a.root)
        a.log('dòng mới khi đang ở cuối')
        pump(a.root)
        results.append(('nhật ký: đang đọc ở trên -> không giật; đang ở cuối -> theo dòng mới',
                        bottom >= 0.999 and stayed and a.log_box.yview()[1] >= 0.999, f'{bottom} {stayed}'))

        check = next(w for w, key, *_ in a._texts if key == 'opt_tracker')
        ui_style.animations_on = lambda: True
        a.tracker_var.set(not a.tracker_var.get())
        job1, mid = getattr(check, '_slide_job', None), str(check.cget('style'))
        a.tracker_var.set(not a.tracker_var.get())
        job2 = getattr(check, '_slide_job', None)
        pending = a.root.tk.splitlist(a.root.tk.call('after', 'info'))
        pump(a.root, 0.3)
        done = str(check.cget('style')), getattr(check, '_slide_job', 'none')
        results.append(('công tắc: đang trượt -> khung giữa, bấm lần hai huỷ lượt cũ, xong -> Switch.TCheckbutton',
                        mid.startswith('A') and job1 and job2 and job1 != job2 and job1 not in pending
                        and job2 in pending and done == ('Switch.TCheckbutton', None), f'{mid} {job1} {job2} {done}'))
        ui_style.animations_on = lambda: False
        a.tracker_var.set(not a.tracker_var.get())
        instant = str(check.cget('style')), getattr(check, '_slide_job', 'none')
        a.tracker_var.set(not a.tracker_var.get())
        results.append(('công tắc: Windows tắt hiệu ứng -> đổi ngay, không hẹn khung nào',
                        instant == ('Switch.TCheckbutton', None), str(instant)))
        ui_style.animations_on = real[5]

        a.limit_vars['max_covenant'].set('1,00')
        a.start()
        bad_style = str(a.limit_entries['max_covenant'].cget('style'))
        other = str(a.limit_entries['max_mystic'].cget('style'))
        a.limit_vars['max_covenant'].set('100')
        fixed = str(a.limit_entries['max_covenant'].cget('style'))
        results.append(('nhập sai -> ô đó tô đỏ (ô khác không), sửa -> hết đỏ, không chạy',
                        bad_style == 'Bad.TEntry' and other in ('', 'TEntry') and fixed == 'TEntry'
                        and a.bot is None and len(errors) == 1, f'{bad_style} / {other} / {fixed}'))

        a.start()
        pump(a.root)
        a.tracker.geometry('+321+234')
        pump(a.root)
        a.hide_tracker()
        a.show_tracker()
        pump(a.root)
        pos = (a.tracker.winfo_x(), a.tracker.winfo_y())
        a.save_settings()
        saved = json.load(open(app.SETTINGS, encoding='utf-8')).get('tracker_pos')
        results.append(('thanh theo dõi mở lại đúng chỗ đã kéo tới, vị trí được lưu', pos == (321, 234)
                        and saved == [321, 234], f'{pos} {saved}'))

        tips = [a.tr_expand_tip.text, a.tr_pause_tip.text]
        a.toggle_pause()
        tips.append(a.tr_pause_tip.text)
        a.set_language('en')
        tips += [a.tr_expand_tip.text, a.tr_pause_tip.text]
        a.toggle_pause()
        tips.append(a.tr_pause_tip.text)
        a.set_language('vi')
        results.append(('thanh theo dõi: chú thích nút mở lại cửa sổ / Tạm dừng / Chạy tiếp, đổi theo ngôn ngữ',
                        tips == ['Mở lại cửa sổ đầy đủ', 'Tạm dừng', 'Chạy tiếp', 'Show the full window again', 'Resume',
                                 'Pause'], str(tips)))

        a.bot.stats.status = 'wait_minimized'
        pump(a.root, 0.35)
        results.append(('trạng thái "Đang chờ" trên giao diện và thanh theo dõi, lý do "Game đang bị thu nhỏ." ở dòng tiến độ',
                        a.status_label.cget('text') == a.tr_status.cget('text') == '● Đang chờ'
                        and a.progress_label.cget('text') == 'Game đang bị thu nhỏ.',
                        f"{a.tr_status.cget('text')} / {a.progress_label.cget('text')}"))
        a.bot.stats.status = 'wait_offscreen'
        pump(a.root, 0.6)
        a.render_stats(a.bot.stats)
        once = list(calls)
        a.bot.stats.status = None
        pump(a.root, 0.35)
        a.sound_var.set(False)
        a.bot.stats.status = 'wait_small'
        pump(a.root, 0.35)
        a.sound_var.set(True)
        tracker_hwnd = ctypes.windll.user32.GetAncestor(a.tracker.winfo_id(), 2)
        results.append(('bot chờ người dùng sửa cửa sổ game -> gọi một lần mỗi lượt chờ, âm theo công tắc âm báo',
                        once == [(tracker_hwnd, True)] and calls == [(tracker_hwnd, True), (tracker_hwnd, False)],
                        str(calls)))
        a.bot.stats.status = None
        stats = a.bot.stats
        a.q.put(('finish', 'ok'))
        pump(a.root, 0.4)

        stats.skystone_spent = 414
        a.run_limits.max_refreshes = 334
        a.root.minsize(1, 1)
        texts = []
        for i, w in enumerate((1500, 900, 1500)):
            a.root.geometry(f'{w}x700')
            pump(a.root, 0.3)
            if i == 0:
                a.render_stats(stats)
                pump(a.root, 0.2)
            texts.append(a.card_values['sky'].cget('text'))
        results.append(('ô Skystone: rộng -> "414 / 1,002", hẹp -> "414", rộng lại -> đầy đủ',
                        texts == ['414 / 1,002', '414', '414 / 1,002'], str(texts)))
        a.on_close()
    finally:
        (app.GameWindow.find, app.GameWindow.needs_admin, app.ShopBot, app.messagebox.showerror, app.attention,
         ui_style.animations_on) = real
        owner.destroy()
    results.append(('không để lại cửa sổ Tk mặc định thừa cho các module chạy sau (cùng tiến trình run_tests.py)',
                    tk._default_root is default_root, repr(tk._default_root)))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
