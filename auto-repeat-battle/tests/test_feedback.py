import os
import sys
import types

import _common
from _common import ATTENTION, report
import arb  # noqa: E402
import ui_style  # noqa: E402
from fakes import crash_callback_checks  # noqa: E402

app = _common.setup_app()


class FakeBot:
    def __init__(self, cfg):
        self.cfg, self.logfile = cfg, os.devnull
        self.waiting = self.paused = self._pause = False
        self.runs_done = self.leif_used = 0
        self.result = None
        self.outcome = None
        self.thread = types.SimpleNamespace(is_alive=lambda: True, join=lambda: None)

    @property
    def pause_requested(self):
        return self._pause

    def request_pause(self):
        self._pause = True

    def resume(self):
        self._pause = False

    def elapsed(self):
        return 30.0

    def start(self):
        pass

    def stop(self):
        pass


def switch_checks(a):
    results = []
    old = getattr(app.App, 'slide_switch', None)
    results.append(('App.slide_switch cũ đã bỏ (dùng ui_style.slide_switch)', old is None, repr(old)))
    styles = {key: str(w.cget('style')) for w, key, _ in a._texts if w.winfo_class() == 'TCheckbutton'}
    want = {'opt_tracker': 'Switch.TCheckbutton', 'opt_auto_always_on': 'TCheckbutton',
            'opt_buy_energy': 'TCheckbutton', 'auto_restore': 'TCheckbutton', 'opt_tap_delay': 'TCheckbutton',
            'opt_tap_offset': 'TCheckbutton'}
    results.append(('chỉ "Thanh theo dõi nhỏ khi chạy" là công tắc; tuỳ chọn khi bấm Bắt đầu là ô tích',
                    styles == want, str(styles)))
    check = next(w for w, key, _ in a._texts if key == 'opt_tracker')
    real = ui_style.animations_on
    try:
        ui_style.animations_on = lambda: True
        a.cfg.tracker = False
        a.root.setvar(str(check.cget('variable')), 0)
        tk_var = check.cget('variable')
        a.root.setvar(str(tk_var), 1)
        first = getattr(check, '_slide_job', None)
        style_mid = str(check.cget('style'))
        a.root.setvar(str(tk_var), 0)
        second = getattr(check, '_slide_job', None)
        pending = a.root.tk.call('after', 'info')
        results.append(('bật: núm bắt đầu trượt (khung A1) và có lượt trượt đang chờ',
                        style_mid == 'A1.Switch.TCheckbutton' and first is not None, f'{style_mid} {first}'))
        results.append(('bấm lại ngay: lượt trượt cũ bị huỷ, lượt mới chạy',
                        first not in pending and second in pending and first != second, f'{first} -> {second}'))
        a.root.after(300, lambda: None)
        for _ in range(30):
            a.root.update()
            a.root.after(15)
        results.append(('trượt xong: kiểu cuối Switch.TCheckbutton, cfg tắt',
                        str(check.cget('style')) == 'Switch.TCheckbutton' and a.cfg.tracker is False
                        and getattr(check, '_slide_job', 1) is None, str(check.cget('style'))))
        ui_style.animations_on = lambda: False
        a.root.setvar(str(tk_var), 1)
        results.append(('Windows tắt hiệu ứng: đổi ngay, không trượt',
                        str(check.cget('style')) == 'Switch.TCheckbutton' and check._slide_job is None
                        and a.cfg.tracker is True, str(check.cget('style'))))
        a.root.setvar(str(tk_var), 0)
        delay = next(w for w, key, _ in a._texts if key == 'opt_tap_delay')
        a.root.setvar(str(delay.cget('variable')), 1)
        results.append(('ô tích "Random tap delay": tích là lưu, không trượt, kiểu giữ TCheckbutton',
                        a.cfg.tap_delay is True and str(delay.cget('style')) == 'TCheckbutton'
                        and getattr(delay, '_slide_job', None) is None, str(delay.cget('style'))))
        a.root.setvar(str(delay.cget('variable')), 0)
    finally:
        ui_style.animations_on = real
    return results


def attention_checks(a):
    results = []
    bot = a.bot = FakeBot(a.cfg)
    a.state = 'running'
    ATTENTION.clear()
    a.render()
    results.append(('đang chạy bình thường: không gọi người dùng', ATTENTION == [], str(ATTENTION)))
    bot.waiting = True
    for _ in range(5):
        a.render()
    results.append(('bot bắt đầu chờ game: gọi đúng một lần, có âm (âm báo bật)', ATTENTION == [True], str(ATTENTION)))
    bot.waiting = False
    a.render()
    a.cfg.sound = False
    bot.waiting = True
    a.render()
    a.render()
    results.append(('lần chờ thứ hai: gọi thêm một lần, âm theo công tắc âm báo (tắt)', ATTENTION == [True, False],
                    str(ATTENTION)))
    a.cfg.sound = True
    bot.waiting = False
    a.render()
    a.state = 'idle'
    return results


def tracker_checks(a):
    results = []
    a.bot = FakeBot(a.cfg)
    a.state = 'running'
    a.show_tracker()
    a.root.update()
    try:
        tips = getattr(a, 'tr_expand_tip', None), getattr(a, 'tr_pause_tip', None)
        if None in tips:
            return [('thanh theo dõi có chú thích nút mở lại cửa sổ và nút Tạm dừng', False, repr(tips))]
        want = {'en': ('Open the full window', 'Pause after this battle', 'Resume'),
                'vi': ('Mở lại cửa sổ đầy đủ', 'Tạm dừng sau trận này', 'Chạy tiếp')}
        for lang in ('en', 'vi'):
            a.set_language(lang)
            a.bot.resume()
            a.render()
            got = tips[0].text, tips[1].text
            a.toggle_pause()
            got += (tips[1].text,)
            a.toggle_pause()
            results.append((f'[{lang}] chú thích nút mở lại / Tạm dừng / Chạy tiếp', got == want[lang], str(got)))
        hwnds, real = [], app.attention
        app.attention = lambda hwnd, sound=True: hwnds.append(hwnd)
        try:
            a.bot.waiting = True
            a.render()
        finally:
            app.attention, a.bot.waiting = real, False
            a.render()
        root_hwnd = app.ctypes.windll.user32.GetAncestor(a.root.winfo_id(), 2)
        results.append(('chờ game lúc đang hiện thanh theo dõi: nháy cửa sổ thanh theo dõi, không phải cửa sổ chính ẩn',
                        len(hwnds) == 1 and hwnds[0] and hwnds[0] != root_hwnd, f'{hwnds} / root {root_hwnd}'))
    finally:
        a.hide_tracker()
        a.state = 'idle'
        a.set_language('en')
    return results


def progress_checks(a):
    results = []
    a.ready_window = lambda: True
    real_bot = app.RepeatBot
    app.RepeatBot = lambda win, cfg, on_log=None, on_update=None, on_activity=None, on_crash=None: FakeBot(cfg)
    a.cfg.tracker = False
    try:
        saved, a.bot = a.bot, None
        a.set_state('idle')
        a.root.update()
        order = a.progress.master.pack_slaves()
        results.append(('chưa chạy: thanh tiến độ hiện, dòng dưới để trống',
                        bool(a.progress.winfo_manager()) and order.index(a.progress) + 1 == order.index(a.progress_label)
                        and a.progress_label.cget('text') == '', a.progress_label.cget('text')))
        a.bot = saved
        for runs, minutes, value in (('', '', 0), ('10', '', 0.3), ('', '2', 0.25), ('', '', 0)):
            a.runs_var.set(runs)
            a.minutes_var.set(minutes)
            a.start()
            a.bot.runs_done = 3
            a.render()
            a.root.update()
            order = a.progress.master.pack_slaves()
            ok = (bool(a.progress.winfo_manager()) and order.index(a.progress) + 1 == order.index(a.progress_label)
                  and abs(float(a.progress['value']) - value) < 1e-6)
            results.append((f'số trận {runs or "∞"}, phút {minutes or "∞"}: thanh tiến độ luôn hiện ngay trên dòng '
                            f'thời gian còn lại, giá trị {value}', ok,
                            f'manager={a.progress.winfo_manager() or "ẩn"} value={a.progress["value"]}'))
            a.state = 'idle'
            a.set_state('stopped')
    finally:
        app.RepeatBot = real_bot
    return results


def log_checks(a):
    a.clear_log()
    for line, level in (('10:00:01 Moved 1.', 'info'), ('10:00:02 Closed a popup.', 'step'), ('10:00:03 Moved 2.', 'info')):
        a.write(line, level)
    shown, whole = a.log_box.get('1.0', 'end-1c'), a.log_view.text()
    not_the_run = {'theme', 'language', 'app_pos', 'tracker_pos', 'adb_serial', 'emulator_choice'}
    missing = [name for name in arb.Settings.__dataclass_fields__ if name not in not_the_run and f'{name}=' not in a.run_settings()]
    return [('nhật ký: dòng thường lệ ẩn, dòng chỉ khác số gộp lại, bản sao chép giữ đủ dòng',
             shown == '10:00:03  Moved 2. ×2\n' and whole == '10:00:01  Moved 1.\n10:00:03  Moved 2.', f'{shown!r} {whole!r}'),
            ('dòng đầu nhật ký có mọi cài đặt đổi cách chạy', not missing and 'auto_always_on=false' in a.run_settings(),
             f'thiếu {missing}: {a.run_settings()}')]


def crash_checks():
    return crash_callback_checks(
        lambda on_crash, on_log: arb.RepeatBot(types.SimpleNamespace(content_width=lambda: 960), arb.Settings(), on_log=on_log,
                                               vision=object(), on_crash=on_crash),
        '_loop', arb.BotError('known problem'))


def main():
    results = crash_checks()
    a = _common.open_app({'sound': True, 'theme': 'light', 'language': 'en', 'tracker': False})
    try:
        results += switch_checks(a)
        results += attention_checks(a)
        results += tracker_checks(a)
        results += progress_checks(a)
        results += log_checks(a)
    finally:
        a.root.destroy()
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
